import type { MaybeRefOrGetter } from 'vue'
import type { EventItem } from '~/types/api'

export const useLiveSeats = () => useState<Record<number, number>>('live-seats', () => ({}))
export const useLiveStatuses = () => useState<Record<number, string>>('live-statuses', () => ({}))

export function useFreeSeats(event: MaybeRefOrGetter<Pick<EventItem, 'id' | 'free_seats'>>) {
    const live = useLiveSeats()
    return computed(() => {
        const { id, free_seats } = toValue(event)
        return live.value[id] ?? free_seats
    })
}

/** Статус из потока главнее того, что пришёл с сервера: мероприятие могли отменить. */
export function useLiveStatus(event: MaybeRefOrGetter<Pick<EventItem, 'id' | 'status'>>) {
    const live = useLiveStatuses()
    return computed(() => {
        const { id, status } = toValue(event)
        return live.value[id] ?? status
    })
}
