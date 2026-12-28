type Participant = { user_id: number, full_name: string, email: string, created_at: string }

export default defineEventHandler(async (event) => {
  const { status, data } = await callApi<Participant[]>(event, `/api/events/${idParam(event)}/registrations`)
  setResponseStatus(event, status)
  if (!Array.isArray(data)) return data ?? null

  // Email в браузер не отдаём: на странице он не нужен. Скрыть поле в шаблоне мало —
  // данные уже ушли бы в DevTools и в кеш ответа, поэтому режем их в BFF.
  return data.map(({ user_id, full_name, created_at }) => ({ user_id, full_name, created_at }))
})
