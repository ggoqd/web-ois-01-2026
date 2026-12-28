import type { H3Event } from 'h3'

type ApiOptions = {
    method?: 'GET' | 'POST' | 'PATCH' | 'DELETE' | 'PUT'
    body?: unknown
}

export async function callApi<T = unknown>(event: H3Event, path: string, options: ApiOptions = {}) {
    const { apiInternalUrl } = useRuntimeConfig(event)
    const cookie = getRequestHeader(event, 'cookie')

    const response = await $fetch.raw<T>(path, {
        baseURL: apiInternalUrl,
        method: options.method,
        body: options.body as Record<string, unknown>,
        headers: cookie ? { cookie } : {},
        ignoreResponseError: true
    })

    for (const setCookie of response.headers.getSetCookie()) {
        appendResponseHeader(event, 'set-cookie', setCookie)
    }

    return { status: response.status, data: response._data as T }
}

export async function relayApi(event: H3Event, path: string, options: ApiOptions = {}) {
    const {status, data} = await callApi(event, path, options)
    setResponseStatus(event, status)
    return data ?? null
}

export function idParam(event: H3Event, name = 'id'): string {
    const value = getRouterParam(event, name) ?? ''
    if (!/^\d+$/.test(value)) {
        throw createError({ status: 404, statusText: 'Not Found' })
    }
    return value
}


/**
 * Поток SSE из API. Отдельный обработчик, потому что штатный прокси (routeRules `/api/**`)
 * не замечает, что браузер закрыл вкладку: соединение с API остаётся открытым,
 * и счётчик зрителей не уменьшается. Здесь при закрытии ответа рвём и запрос к API.
 */
export async function relayLiveStream(event: H3Event, path: string): Promise<string | void> {
    const { apiInternalUrl } = useRuntimeConfig(event)
    // отвечаем потоком в любом случае: на 502 EventSource сдаётся навсегда,
    // а пустой поток с retry он переподключит сам
    setResponseStatus(event, 200)
    setHeader(event, 'content-type', 'text/event-stream; charset=utf-8')
    setHeader(event, 'cache-control', 'no-cache, no-transform')

    const abort = new AbortController()
    event.node.res.on('close', () => abort.abort())
    // после ухода браузера запись в сокет ругается EPIPE: это не ошибка сервера
    event.node.res.on('error', () => abort.abort())

    const upstream = await fetch(`${apiInternalUrl}${path}`, {
        headers: { accept: 'text/event-stream' },
        signal: abort.signal,
    }).catch(() => null)

    if (!upstream?.body) {
        return 'retry: 3000\n\n'
    }

    event.node.res.flushHeaders()

    const reader = upstream.body.getReader()
    try {
        for (;;) {
            const { done, value } = await reader.read()
            if (done) break
            if (event.node.res.destroyed || event.node.res.writableEnded) break
            event.node.res.write(value)
        }
    } catch {
        // вкладку закрыли или API пропал — для потока это обычное завершение
    } finally {
        reader.cancel().catch(() => {})
        if (!event.node.res.destroyed) event.node.res.end()
    }
}
