export default defineEventHandler((event) => {
    const id = idParam(event)
    return relayLiveStream(event, `/api/live/events/${id}/viewers`)
})
