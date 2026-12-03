<script setup>
import { onMounted, reactive, ref } from 'vue'
import ContentDiff from './ContentDiff.vue'
import { useI18n } from '@/i18n'
import { loadHistory, published, restoreVersion } from '@/content/store.js'
import { contentVersion } from '@/api/adminApi.js'
import { diffContent } from '@/content/diff.js'
import { useAdminError } from '@/composables/useAdminError.js'

const { t, locale } = useI18n()
const errorText = useAdminError()

const versions = ref([])
const loading = ref(true)
const error = ref('')
const busy = ref(null)
const flash = ref(null)

async function load() {
  loading.value = true
  error.value = ''
  try {
    versions.value = await loadHistory()
  } catch (err) {
    error.value = errorText(err)
  } finally {
    loading.value = false
  }
}

const current = () => versions.value[0]?.version ?? 0

async function restore(version) {
  const question = version === 0
    ? t('admin.content.restoreDefaultConfirm')
    : t('admin.content.restoreConfirm', { version })
  if (!window.confirm(question)) return
  busy.value = version
  flash.value = null
  try {
    await restoreVersion(version)
    flash.value = { text: t('admin.content.restored', { version: published.version }) }
    await load()
  } catch (err) {
    flash.value = { text: errorText(err), error: true }
  } finally {
    busy.value = null
  }
}

const formatDate = (value) => {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleString(locale.value === 'en' ? 'en-GB' : 'cs-CZ', { dateStyle: 'medium', timeStyle: 'short' })
}

const openDiffs = reactive({})
const versionData = new Map()

async function dataOf(version) {
  if (version <= 0) return null
  if (!versionData.has(version)) versionData.set(version, (await contentVersion(version)).data)
  return versionData.get(version)
}

async function toggleDiff(version) {
  if (openDiffs[version]) {
    delete openDiffs[version]
    return
  }
  openDiffs[version] = { loading: true }
  try {
    const [previous, current] = await Promise.all([dataOf(version - 1), dataOf(version)])
    openDiffs[version] = { changes: diffContent(previous, current) }
  } catch (err) {
    openDiffs[version] = { error: errorText(err) }
  }
}

onMounted(load)
</script>

<template>
  <section class="ch">
    <p class="sub small">{{ t('admin.content.intro') }}</p>
    <p v-if="flash" class="flash" :class="{ error: flash.error }" role="status">{{ flash.text }}</p>
    <p v-if="loading" class="sub">…</p>
    <p v-else-if="error" class="flash error" role="alert">{{ error }}</p>
    <template v-else>
      <p v-if="!versions.length" class="sub">{{ t('admin.content.empty') }}</p>
      <ol class="list">
        <li v-for="item in versions" :key="item.version" class="row">
          <div class="info">
            <b>{{ t('admin.content.version', { version: item.version }) }}</b>
            <span v-if="item.version === current()" class="pill">{{ t('admin.content.current') }}</span>
            <span class="sub small">{{ formatDate(item.created_at) }}<template v-if="item.author"> · {{ item.author }}</template></span>
            <span class="sub tiny">{{ t('admin.content.changes', { count: item.changes }) }}</span>
            <span v-if="item.note" class="vnote">{{ item.note }}</span>
          </div>
          <div class="actions">
            <button type="button" class="btn btn--sm btn--ghost" :aria-expanded="Boolean(openDiffs[item.version])" @click="toggleDiff(item.version)">
              {{ openDiffs[item.version] ? t('admin.content.hideChanges') : t('admin.content.showChanges') }}
            </button>
            <button
              v-if="item.version !== current()"
              type="button"
              class="btn btn--sm btn--ghost"
              :disabled="busy !== null"
              @click="restore(item.version)"
            >
              {{ t('admin.content.restore') }}
            </button>
          </div>
          <div v-if="openDiffs[item.version]" class="diff-wrap">
            <p v-if="openDiffs[item.version].loading" class="sub small">…</p>
            <p v-else-if="openDiffs[item.version].error" class="flash error">{{ openDiffs[item.version].error }}</p>
            <ContentDiff v-else :changes="openDiffs[item.version].changes" />
          </div>
        </li>
        <li v-if="versions.length" class="row">
          <div class="info">
            <b>{{ t('admin.content.default') }}</b>
          </div>
          <button type="button" class="btn btn--sm btn--ghost" :disabled="busy !== null" @click="restore(0)">
            {{ t('admin.content.restore') }}
          </button>
        </li>
      </ol>
    </template>
  </section>
</template>

<style scoped>
.ch { display: grid; gap: 12px; }
.list { list-style: none; margin: 0; padding: 0; border: 1px solid var(--border); border-radius: var(--r); overflow: hidden; }
.row { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 14px; border-top: 1px solid var(--border); background: var(--bg); }
.actions { display: flex; gap: 6px; flex-wrap: wrap; }
.diff-wrap { flex-basis: 100%; }
.row:first-child { border-top: 0; }
.info { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; min-width: 0; }
.vnote { flex-basis: 100%; font-size: 14px; color: var(--text-2); font-style: italic; }
.flash { padding: 10px 12px; border-radius: var(--r-sm); background: var(--lic-public-bg); color: var(--lic-public-fg); font-size: 14px; }
.flash.error { background: var(--lic-library-bg); color: var(--lic-library-fg); }
</style>
