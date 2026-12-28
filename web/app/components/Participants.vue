<script setup lang="ts">
import type { Participant } from '~/types/api'

const props = defineProps<{ eventId: number }>()

// Список запрашиваем только из браузера: в HTML от сервера его быть не должно,
// иначе он попадёт в кеш страницы и станет общим для всех.
const { data: participants, error } = await useFetch<Participant[]>(
  () => `/bff/events/${props.eventId}/participants`,
  { server: false },
)
</script>

<template>
  <ClientOnly>
    <section class="participants">
      <h2>Участники ({{ participants?.length ?? 0 }})</h2>

      <p v-if="error" class="form__error" role="alert">Не удалось загрузить список участников.</p>
      <p v-else-if="!participants?.length" class="empty">Пока никто не записался.</p>
      <ol v-else class="participants__list">
        <li v-for="person in participants" :key="person.user_id">
          <span>{{ person.full_name }}</span>
          <time :datetime="person.created_at">{{ formatDateTime(person.created_at) }}</time>
        </li>
      </ol>
    </section>
  </ClientOnly>
</template>
