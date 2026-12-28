import type { MaybeRefOrGetter } from 'vue'

export type LiveConnection = 'connecting' | 'open'

/** Состояние потока для индикатора в шапке. */
export const useLiveConnection = () => useState<LiveConnection>('live-connection', () => 'connecting')

export interface LiveSource {
  open: () => void
  close: () => void
}

/**
 * Поток SSE: подписка на события и повторное открытие после переподключения.
 * Первым всегда приходит снимок, поэтому числа после возвращения к вкладке верные.
 */
export function liveStream(
  url: string,
  handlers: Record<string, (data: never) => void>,
  options: { track?: boolean } = {},
): LiveSource {
  const connection = useLiveConnection()
  let source: EventSource | null = null

  function note(state: LiveConnection) {
    if (options.track) connection.value = state
  }

  function open() {
    if (!import.meta.client || source) return
    source = new EventSource(url)
    for (const [name, handler] of Object.entries(handlers)) {
      source.addEventListener(name, (message) => handler(JSON.parse((message as MessageEvent).data)))
    }
    // open/error у EventSource: переподключение делает сам браузер, нам остаётся показать статус
    source.addEventListener('open', () => note('open'))
    source.addEventListener('error', () => {
      note('connecting')
      if (source?.readyState === EventSource.CLOSED) {
        source = null
      }
    })
  }

  function close() {
    source?.close()
    source = null
  }

  return { open, close }
}

const HIDDEN_LIMIT = 60_000

/**
 * Скрытую вкладку отпускаем: через минуту поток закрывается, при возвращении открывается снова.
 * Возвращает функцию отписки.
 */
export function pauseWhenHidden(stream: LiveSource): () => void {
  if (!import.meta.client) return () => {}
  let timer: ReturnType<typeof setTimeout> | undefined
  let paused = false

  function onVisibilityChange() {
    if (document.visibilityState === 'hidden') {
      timer = setTimeout(() => {
        paused = true
        stream.close()
      }, HIDDEN_LIMIT)
      return
    }
    clearTimeout(timer)
    if (paused) {
      paused = false
      stream.open()
    }
  }

  document.addEventListener('visibilitychange', onVisibilityChange)
  return () => document.removeEventListener('visibilitychange', onVisibilityChange)
}
