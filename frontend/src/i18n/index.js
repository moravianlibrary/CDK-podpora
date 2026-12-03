import { inject, ref } from 'vue'
import cs from './cs.js'
import en from './en.js'
import { noteString, override } from '@/content/store.js'

const I18N_KEY = Symbol('i18n')

const messages = { cs, en }

export const defaultMessages = messages
export const defaultString = (locale, key) => messages[locale]?.[key] ?? null

const LOCKED_PREFIXES = ['admin.', 'edit.', 'status.']
export const isEditableString = (key) => !LOCKED_PREFIXES.some((prefix) => key.startsWith(prefix))
export const editableStringKeys = () => Object.keys(messages.cs).filter(isEditableString)
const SUPPORTED_LOCALES = Object.keys(messages)
const STORAGE_KEY = 'locale'

function resolveInitialLocale() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (stored && SUPPORTED_LOCALES.includes(stored)) return stored
  } catch {
    return 'cs'
  }
  return 'cs'
}

export function createI18n() {
  const locale = ref(resolveInitialLocale())

  function setLocale(code) {
    if (!SUPPORTED_LOCALES.includes(code)) return
    locale.value = code
    document.documentElement.lang = code
    try {
      localStorage.setItem(STORAGE_KEY, code)
    } catch {
      return
    }
  }

  function t(key, params) {
    noteString(key)
    const editable = isEditableString(key)
    const msg = (editable ? override('strings', locale.value, key) : null)
      ?? messages[locale.value]?.[key]
      ?? (editable ? override('strings', 'cs', key) : null)
      ?? messages.cs?.[key]
      ?? key
    if (!params) return msg
    return msg.replace(/\{(\w+)\}/g, (_, k) => params[k] ?? `{${k}}`)
  }

  document.documentElement.lang = locale.value

  return {
    install(app) {
      app.provide(I18N_KEY, { locale, setLocale, t })
    },
  }
}

export function useI18n() {
  const ctx = inject(I18N_KEY)
  if (!ctx) throw new Error('i18n not installed — call app.use(createI18n())')
  return ctx
}
