<script setup lang="ts">
import type { Club, EventItem, Room } from '~/types/api'

const props = defineProps<{
  clubs: Club[]
  rooms: Room[]
  event?: EventItem
}>()

const editing = computed(() => !!props.event)

const form = reactive({
  title: props.event?.title ?? '',
  description: props.event?.description ?? '',
  club_id: (props.event?.club_id ?? (props.clubs.length === 1 ? props.clubs[0]!.id : null)) as number | null,
  room_id: (props.event?.room_id ?? null) as number | null,
  date: props.event ? tomskDate(props.event.starts_at) : '',
  start: props.event ? tomskTime(props.event.starts_at) : '18:00',
  end: props.event ? tomskTime(props.event.ends_at) : '20:00',
  capacity: props.event?.capacity ?? 30,
})

const room = computed(() => props.rooms.find(r => r.id === form.room_id))

const error = ref('')
const pending = ref(false)

async function submit() {
  error.value = ''
  pending.value = true
  const body = {
    title: form.title,
    description: form.description,
    club_id: form.club_id,
    room_id: form.room_id,
    starts_at: tomskIso(form.date, form.start),
    ends_at: tomskIso(form.date, form.end),
    capacity: form.capacity,
  }
  try {
    if (props.event) {
      const { club_id, ...changes } = body
      await $fetch(`/bff/events/${props.event.id}`, { method: 'PATCH', body: changes })
      await navigateTo(`/events/${props.event.id}`)
    }
    else {
      const created = await $fetch<EventItem>('/bff/events', { method: 'POST', body })
      await navigateTo(`/events/${created.id}`)
    }
  }
  catch (e) {
    error.value = apiErrorMessage(e)
  }
  finally {
    pending.value = false
  }
}
</script>

<template>
  <form class="form form--wide" @submit.prevent="submit">
    <h1>{{ editing ? 'Изменить мероприятие' : 'Новое мероприятие' }}</h1>

    <label class="field">
      <span>Название</span>
      <input v-model.trim="form.title" required minlength="3" maxlength="200">
    </label>

    <label class="field">
      <span>Описание</span>
      <textarea v-model.trim="form.description" rows="4" maxlength="5000" />
    </label>

    <div class="form__row">
      <label class="field">
        <span>Клуб</span>
        <select v-model.number="form.club_id" :disabled="editing" required>
          <option :value="null" disabled>Выберите клуб</option>
          <option v-for="club in clubs" :key="club.id" :value="club.id">{{ club.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>Аудитория</span>
        <select v-model.number="form.room_id" required>
          <option :value="null" disabled>Выберите аудиторию</option>
          <option v-for="r in rooms" :key="r.id" :value="r.id">{{ r.name }} — до {{ r.capacity }} мест</option>
        </select>
      </label>
    </div>

    <div class="form__row">
      <label class="field">
        <span>Дата</span>
        <input v-model="form.date" type="date" required>
      </label>
      <label class="field">
        <span>Начало</span>
        <input v-model="form.start" type="time" required>
      </label>
      <label class="field">
        <span>Конец</span>
        <input v-model="form.end" type="time" required>
      </label>
      <label class="field">
        <span>Мест</span>
        <input v-model.number="form.capacity" type="number" required min="1" :max="room?.capacity ?? 1000">
      </label>
    </div>

    <p class="form__hint">
      Время — по Томску.
      {{ editing ? 'Клуб у существующего мероприятия не меняется.' : 'После создания мероприятие уходит на модерацию.' }}
    </p>
    <p v-if="error" class="form__error" role="alert">{{ error }}</p>
    <button class="button" :disabled="pending">
      {{ pending ? 'Сохраняем…' : (editing ? 'Сохранить' : 'Создать') }}
    </button>
  </form>
</template>
