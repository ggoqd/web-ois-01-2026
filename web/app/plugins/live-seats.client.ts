import type { SeatsUpdate } from '~/types/api'

export default defineNuxtPlugin(() => {
  const seats = useLiveSeats()
  const statuses = useLiveStatuses()
  onNuxtReady(() => {
    const stream = liveStream('/bff/live/seats', {
      snapshot(items: SeatsUpdate[]) {
        seats.value = Object.fromEntries(items.map(item => [item.event_id, item.free_seats]))
        statuses.value = Object.fromEntries(items.map(item => [item.event_id, item.status]))
      },
      seats(update: SeatsUpdate) {
        seats.value[update.event_id] = update.free_seats
        statuses.value[update.event_id] = update.status
      },
    }, { track: true })

    stream.open()
    pauseWhenHidden(stream)
  })
})
