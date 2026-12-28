<script setup lang="ts">
import type { Club, EventItem, Room } from '~/types/api'

definePageMeta({ middleware: 'organizer' })
useSeoMeta({ title: 'Изменить мероприятие', robots: 'noindex' })

const route = useRoute()
const user = useUser()

const { data: event, error } = await useFetch<EventItem>(() => `/api/events/${route.params.id}`)

if (error.value || !event.value) {
  const notFound = !error.value || error.value.status === 404 || error.value.status === 422
  throw createError({
    status: notFound ? 404 : 502,
    statusText: notFound ? 'Not Found' : 'Bad Gateway',
    message: notFound ? 'Такого мероприятия нет' : 'Не удалось загрузить мероприятие',
    fatal: true,
  })
}

// Мероприятием управляют администратор и организаторы его клуба. Проверяем здесь, потому что
// middleware organizer смотрит только роль: организатор чужого клуба тоже организатор.
const canManage = computed(() => {
  const me = user.value
  if (!me) return false
  if (me.role === 'admin') return true
  return me.role === 'organizer' && me.clubs.some(club => club.id === event.value?.club_id)
})

if (!canManage.value) {
  throw createError({
    status: 403,
    statusText: 'Forbidden',
    message: 'Это мероприятие ведёт другой клуб',
    fatal: true,
  })
}

const { data: options } = await useFetch<{ clubs: Club[], rooms: Room[] }>('/bff/event-form')
</script>

<template>
  <EventForm v-if="options && event" :clubs="options.clubs" :rooms="options.rooms" :event="event" />
</template>
