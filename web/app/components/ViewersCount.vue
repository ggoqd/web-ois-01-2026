<script setup lang="ts">
import type { ViewersUpdate } from '~/types/api'

const props = defineProps<{ eventId: number }>()

const viewers = ref<number | null>(null)
let stop: (() => void) | undefined

onMounted(() => {
  const stream = liveStream(`/bff/live/events/${props.eventId}/viewers`, {
    viewers(update: ViewersUpdate) {
      viewers.value = update.viewers
    },
  })
  stream.open()
  stop = pauseWhenHidden(stream)
})

onUnmounted(() => {
  stop?.()
})
</script>

<template>
  <p class="viewers">Сейчас смотрят: {{ viewers ?? '…' }}</p>
</template>
