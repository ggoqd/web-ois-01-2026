type Credentials = { full_name: string, email: string, password: string }

const CREATED_WITHOUT_SESSION = 'Аккаунт создан, но войти автоматически не удалось. Войдите с этим паролем.'

export default defineEventHandler(async (event) => {
  const body = await readBody<Credentials>(event)

  const registered = await callApi(event, '/api/auth/register', { method: 'POST', body })
    .catch(() => ({ status: 502, data: { detail: 'Сервис регистрации недоступен. Попробуйте позже.' } }))
  if (registered.status !== 201) {
    setResponseStatus(event, registered.status)
    return registered.data
  }

  // Входим сразу в BFF: браузеру нужна только cookie, а человеку — не вводить пароль второй раз.
  const logged = await callApi(event, '/api/auth/login', {
    method: 'POST',
    body: { email: body.email, password: body.password },
  }).catch(() => ({ status: 502, data: null }))

  if (logged.status !== 201) {
    // Учётная запись уже существует, но сессии нет. Говорим прямо: регистрация прошла,
    // нужно войти вручную. Иначе человек попробует зарегистрироваться снова и получит 409.
    setResponseStatus(event, 502)
    return { detail: CREATED_WITHOUT_SESSION, registered: true }
  }

  return logged.data
})
