<script setup lang="ts">
import type { User } from '~/types/api'

const route = useRoute()
const user = useUser()

const form = reactive({ full_name: '', email: '', password: '' })
const fieldErrors = reactive<Record<string, string>>({})
const error = ref('')
const pending = ref(false)
const loginHint = ref('')

const next = computed(() => {
  const value = String(route.query.next ?? '/')
  return value.startsWith('/') && !value.startsWith('//') && !value.startsWith('/\\') ? value : '/'
})

const MESSAGES: Record<string, string> = {
  full_name: 'Имя — не короче 2 символов',
  email: 'Проверьте адрес почты',
  password: 'Пароль — не короче 15 символов',
}

function showError(e: unknown) {
  const data = (e as { data?: { detail?: unknown, registered?: boolean } } | null)?.data
  const status = (e as { status?: number, statusCode?: number } | null)
  const code = status?.status ?? status?.statusCode

  for (const key of Object.keys(fieldErrors)) delete fieldErrors[key]
  error.value = ''
  loginHint.value = ''

  if (Array.isArray(data?.detail)) {
    for (const item of data.detail as { loc?: (string | number)[] }[]) {
      const field = String(item.loc?.[item.loc.length - 1] ?? '')
      fieldErrors[field] = MESSAGES[field] ?? 'Проверьте значение'
    }
    return
  }

  if (code === 409) {
    fieldErrors.email = 'Этот email уже зарегистрирован'
    return
  }

  error.value = typeof data?.detail === 'string' ? data.detail : ''
  if (!error.value) error.value = 'Не удалось зарегистрироваться. Попробуйте ещё раз.'
  if (data?.registered) loginHint.value = form.email
}

async function submit() {
  pending.value = true
  try {
    user.value = await $fetch<User>('/bff/register', { method: 'POST', body: { ...form } })
    await navigateTo(next.value)
  }
  catch (e) {
    showError(e)
  }
  finally {
    pending.value = false
  }
}

useSeoMeta({ title: 'Регистрация', robots: 'noindex' })
</script>

<template>
  <form class="form" @submit.prevent="submit">
    <h1>Регистрация</h1>

    <label class="field">
      <span>Имя и фамилия</span>
      <input
        v-model.trim="form.full_name"
        type="text"
        autocomplete="name"
        required
        minlength="2"
        maxlength="200"
        :aria-invalid="!!fieldErrors.full_name"
      >
      <small v-if="fieldErrors.full_name" class="field__error" role="alert">{{ fieldErrors.full_name }}</small>
    </label>

    <label class="field">
      <span>Email</span>
      <input
        v-model.trim="form.email"
        type="email"
        autocomplete="username"
        required
        :aria-invalid="!!fieldErrors.email"
      >
      <small v-if="fieldErrors.email" class="field__error" role="alert">{{ fieldErrors.email }}</small>
    </label>

    <label class="field">
      <span>Пароль</span>
      <input
        v-model="form.password"
        type="password"
        autocomplete="new-password"
        required
        minlength="15"
        maxlength="128"
        :aria-invalid="!!fieldErrors.password"
      >
      <small v-if="fieldErrors.password" class="field__error" role="alert">{{ fieldErrors.password }}</small>
      <small class="form__hint">Не короче 15 символов.</small>
    </label>

    <p v-if="error" class="form__error" role="alert">
      {{ error }}
      <NuxtLink v-if="loginHint" :to="{ path: '/login', query: { next, email: loginHint } }">Войти</NuxtLink>
    </p>

    <button class="button" :disabled="pending">{{ pending ? 'Создаём…' : 'Зарегистрироваться' }}</button>

    <p class="form__hint">
      Уже есть аккаунт?
      <NuxtLink :to="{ path: '/login', query: { next } }">Войти</NuxtLink>
    </p>
  </form>
</template>
