import { computed, reactive, watch } from 'vue'
import config from '@/config.js'
import { contentHistory, contentVersion, publishContent } from '@/api/adminApi.js'

export const LOCALES = ['cs', 'en']
const DRAFT_KEY = 'podpora-content-draft'

const emptyMaps = () => ({ cs: {}, en: {} })
const has = (obj, key) => Boolean(obj) && obj[key] !== undefined
const clone = (value) => (value === undefined ? undefined : JSON.parse(JSON.stringify(value)))

export const published = reactive({
  version: 0,
  loaded: false,
  data: { strings: emptyMaps(), blocks: emptyMaps(), topics: null },
})

function readDraft() {
  const empty = { strings: emptyMaps(), blocks: emptyMaps(), topics: undefined }
  try {
    const stored = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null')
    if (!stored || typeof stored !== 'object') return empty
    for (const kind of ['strings', 'blocks']) {
      for (const locale of LOCALES) {
        const entries = stored[kind]?.[locale]
        if (entries && typeof entries === 'object') empty[kind][locale] = entries
      }
    }
    if (has(stored, 'topics')) empty.topics = stored.topics
  } catch {
  }
  return empty
}

export const draft = reactive(readDraft())

watch(draft, (value) => {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify(value))
  } catch {
  }
}, { deep: true })

export const editor = reactive({ active: false, preview: false, panel: null })

export const openPanel = (panel) => { editor.panel = panel }
export const closePanel = () => { editor.panel = null }

const EDITING_KEY = 'podpora-editing'

function rememberEditing(on) {
  try {
    if (on) sessionStorage.setItem(EDITING_KEY, '1')
    else sessionStorage.removeItem(EDITING_KEY)
  } catch {
  }
}

export function wasEditing() {
  try {
    return sessionStorage.getItem(EDITING_KEY) === '1'
  } catch {
    return false
  }
}

export function startEditing() {
  editor.active = true
  editor.preview = false
  rememberEditing(true)
}

export function stopEditing({ remember = false } = {}) {
  editor.active = false
  editor.preview = false
  editor.panel = null
  if (!remember) rememberEditing(false)
}

export function override(kind, locale, key) {
  if (editor.active && has(draft[kind][locale], key)) return draft[kind][locale][key]
  const map = published.data[kind]?.[locale]
  return has(map, key) ? map[key] : null
}

export const publishedOverride = (kind, locale, key) => {
  const map = published.data[kind]?.[locale]
  return has(map, key) ? map[key] : null
}

export const isOverridden = (kind, locale, key) => override(kind, locale, key) !== null

export function effectiveTopics(defaults) {
  if (editor.active && draft.topics !== undefined) return draft.topics ?? defaults
  return published.data.topics ?? defaults
}

export function setDraft(kind, locale, key, value, defaultValue) {
  const entries = draft[kind][locale]
  const current = publishedOverride(kind, locale, key)
  const live = current ?? defaultValue ?? ''
  if (value === null || value === (defaultValue ?? '')) {
    if (current === null) delete entries[key]
    else entries[key] = null
    return
  }
  if (value === live) delete entries[key]
  else entries[key] = value
}

export function setDraftTopics(list, defaults) {
  const base = published.data.topics ?? defaults
  if (list === null || JSON.stringify(list) === JSON.stringify(defaults)) {
    draft.topics = published.data.topics === null ? undefined : null
  } else if (JSON.stringify(list) === JSON.stringify(base)) {
    draft.topics = undefined
  } else {
    draft.topics = clone(list)
  }
}

export const draftChanges = computed(() => {
  const changes = []
  for (const kind of ['strings', 'blocks']) {
    for (const locale of LOCALES) {
      for (const [key, value] of Object.entries(draft[kind][locale])) {
        changes.push({ kind, locale, key, reset: value === null })
      }
    }
  }
  if (draft.topics !== undefined) changes.push({ kind: 'topics', reset: draft.topics === null })
  return changes
})

export function discardDraft() {
  for (const kind of ['strings', 'blocks']) {
    for (const locale of LOCALES) draft[kind][locale] = {}
  }
  draft.topics = undefined
}

function applyDraft(base) {
  const data = clone(base)
  for (const kind of ['strings', 'blocks']) {
    for (const locale of LOCALES) {
      data[kind][locale] ||= {}
      for (const [key, value] of Object.entries(draft[kind][locale])) {
        if (value === null) delete data[kind][locale][key]
        else data[kind][locale][key] = value
      }
    }
  }
  if (draft.topics !== undefined) data.topics = clone(draft.topics)
  return data
}

function pruneDraft() {
  for (const kind of ['strings', 'blocks']) {
    for (const locale of LOCALES) {
      const entries = draft[kind][locale]
      for (const [key, value] of Object.entries(entries)) {
        if (value === publishedOverride(kind, locale, key)) delete entries[key]
      }
    }
  }
  if (draft.topics !== undefined && JSON.stringify(draft.topics) === JSON.stringify(published.data.topics)) {
    draft.topics = undefined
  }
}

function setPublished(version, data) {
  published.version = version
  published.data = {
    strings: { ...emptyMaps(), ...(data?.strings || {}) },
    blocks: { ...emptyMaps(), ...(data?.blocks || {}) },
    topics: data?.topics ?? null,
  }
  published.loaded = true
}

export async function loadContent() {
  try {
    const response = await fetch(`${config.formsApiBase}/content`, { headers: { Accept: 'application/json' } })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const body = await response.json()
    setPublished(body.version || 0, body.data)
  } catch {
    published.loaded = true
  }
}

export async function publishDraft(note = '') {
  try {
    const saved = await publishContent(published.version, applyDraft(published.data), note)
    setPublished(saved.version, saved.data)
    discardDraft()
    return { ok: true }
  } catch (error) {
    if (error?.status === 409) {
      await loadContent()
      pruneDraft()
      return { conflict: true }
    }
    throw error
  }
}

export const loadHistory = async () => (await contentHistory()).versions || []

export async function restoreVersion(version) {
  await loadContent()
  const data = version === 0
    ? { strings: emptyMaps(), blocks: emptyMaps(), topics: null }
    : (await contentVersion(version)).data
  const saved = await publishContent(published.version, data, `Obnoveno z verze ${version}`)
  setPublished(saved.version, saved.data)
  pruneDraft()
}

const usedByPath = new Map()

export function noteString(key) {
  const path = typeof window === 'undefined' ? '' : window.location.pathname
  let keys = usedByPath.get(path)
  if (!keys) {
    keys = new Set()
    usedByPath.set(path, keys)
  }
  keys.add(key)
}

export const stringsUsedOn = (path) => [...(usedByPath.get(path) || [])]
