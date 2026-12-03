<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useI18n } from '@/i18n'
import { getJson } from '@/api/statusApi.js'
import { statusColor } from '@/lib/status.js'
import {
  baselineImage,
  clearNotice,
  downloadLog,
  measureNow,
  measureStatus,
  monitoringHealth,
  monitoringLibraries,
  rebaseline,
  rebaselineAll,
  recycleBrowser,
  setNotice,
} from '@/api/adminApi.js'
import { useAdminError } from '@/composables/useAdminError.js'

const { t, locale } = useI18n()
const errorText = useAdminError()

const notice = ref('')
const savedNotice = ref('')
const health = ref(null)
const libraries = ref([])
const loading = ref(false)
const error = ref('')
const flash = ref({ text: '', error: false })
const busy = ref('')
const preview = ref({ id: '', url: '' })
const logDate = ref(new Date().toISOString().slice(0, 10))
const logKind = ref('jsonl')

const sortedLibraries = computed(() =>
  [...libraries.value].sort((a, b) => (a.shortName || a.name).localeCompare(b.shortName || b.name, 'cs')),
)

function say(text, isError = false) {
  flash.value = { text, error: isError }
}

async function run(key, action, success) {
  busy.value = key
  try {
    const result = await action()
    if (success) say(typeof success === 'function' ? success(result) : success)
    return result
  } catch (err) {
    say(errorText(err), true)
    return null
  } finally {
    busy.value = ''
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [summary, healthData, libs] = await Promise.all([
      getJson('/client/summary'),
      monitoringHealth(),
      monitoringLibraries(),
    ])
    savedNotice.value = summary?.adminMessage?.message || ''
    notice.value = savedNotice.value
    health.value = healthData
    libraries.value = libs
  } catch (err) {
    error.value = errorText(err)
  } finally {
    loading.value = false
  }
}

const saveNotice = () =>
  run('notice', () => setNotice(notice.value.trim()), () => {
    savedNotice.value = notice.value.trim()
    return t('admin.notice.saved')
  })

const removeNotice = () =>
  run('notice', clearNotice, () => {
    savedNotice.value = ''
    notice.value = ''
    return t('admin.notice.removed')
  })

const jobs = reactive({})
const now = ref(Date.now())
const POLL_MS = 2000
const GIVE_UP_MS = 5 * 60 * 1000
let pollTimer = null
let clockTimer = null

const libName = (id) => {
  if (id === '__shell__') return t('admin.mon.portal')
  const lib = libraries.value.find((item) => item.id === id)
  return lib ? lib.shortName || lib.name : id
}
const jobActive = (id) => ['queued', 'running'].includes(jobs[id]?.state)
const anyActive = () => Object.keys(jobs).some(jobActive)

async function pollJobs() {
  const ids = Object.keys(jobs).filter(jobActive)
  let finished = false
  await Promise.all(ids.map(async (id) => {
    const job = jobs[id]
    if (Date.now() - job.clickedAt > GIVE_UP_MS) {
      jobs[id] = { state: 'timeout' }
      return
    }
    try {
      const status = await measureStatus(id, job.since)
      if (status.state === 'done' && status.result) {
        jobs[id] = { state: 'done', result: status.result }
        finished = true
      } else if (status.state === 'running') {
        jobs[id] = { ...job, state: 'running', runningSince: job.state === 'running' ? job.runningSince : Date.now() }
      } else if (status.state === 'queued') {
        jobs[id] = { ...job, state: 'queued', position: status.position, busyWith: status.busyWith }
      }
    } catch {
      jobs[id] = { state: 'error' }
    }
  }))
  if (finished) {
    try {
      libraries.value = await monitoringLibraries()
    } catch {
    }
  }
  if (anyActive()) pollTimer = setTimeout(pollJobs, POLL_MS)
  else {
    pollTimer = null
    clearInterval(clockTimer)
    clockTimer = null
  }
}

function startPolling() {
  if (!clockTimer) clockTimer = setInterval(() => { now.value = Date.now() }, 1000)
  if (!pollTimer) pollTimer = setTimeout(pollJobs, 300)
}

async function measure(lib) {
  if (jobActive(lib.id)) return
  try {
    const result = await measureNow(lib.id)
    if (result.reason === 'cooldown') {
      jobs[lib.id] = { state: 'cooldown', retryIn: result.retryInSec || 0 }
      return
    }
    jobs[lib.id] = { state: 'queued', since: result.requestedAt, clickedAt: Date.now() }
    startPolling()
  } catch (err) {
    say(errorText(err), true)
  }
}

function jobText(id) {
  const job = jobs[id]
  if (!job) return ''
  switch (job.state) {
    case 'queued':
      return job.busyWith && job.busyWith !== id
        ? t('admin.mon.job.queuedBusy', { position: job.position || 1, name: libName(job.busyWith) })
        : t('admin.mon.job.queued')
    case 'running':
      return t('admin.mon.job.running', { seconds: Math.max(0, Math.round((now.value - job.runningSince) / 1000)) })
    case 'done': {
      const status = t(`status.label.${job.result.status}`)
      const load = job.result.loadSec
      return load != null
        ? t('admin.mon.job.doneLoad', { status, seconds: load.toLocaleString(locale.value === 'en' ? 'en-GB' : 'cs-CZ', { maximumFractionDigits: 1 }) })
        : t('admin.mon.job.done', { status })
    }
    case 'cooldown':
      return t('admin.mon.job.cooldown', { seconds: job.retryIn })
    case 'timeout':
      return t('admin.mon.job.timeout')
    default:
      return t('admin.mon.job.error')
  }
}

function retake(lib) {
  if (!window.confirm(t('admin.mon.rebaselineConfirm', { name: lib.shortName || lib.name }))) return
  run(`rebaseline:${lib.id}`, () => rebaseline(lib.id), t('admin.mon.rebaselineQueued', { name: lib.shortName || lib.name }))
}

function retakeAll() {
  if (!window.confirm(t('admin.mon.rebaselineAllConfirm'))) return
  run('rebaselineAll', rebaselineAll, t('admin.mon.rebaselineAllQueued'))
}

const recycle = () => run('recycle', recycleBrowser, t('admin.mon.recycleQueued'))

function closePreview() {
  if (preview.value.url) URL.revokeObjectURL(preview.value.url)
  preview.value = { id: '', url: '' }
}

async function togglePreview(lib) {
  if (preview.value.id === lib.id) {
    closePreview()
    return
  }
  const url = await run(`preview:${lib.id}`, () => baselineImage(lib.id))
  if (!url) return
  closePreview()
  preview.value = { id: lib.id, url }
}

const download = () => run('log', () => downloadLog(logDate.value, logKind.value))

function formatDate(value) {
  const date = new Date(typeof value === 'number' && value < 1e12 ? value * 1000 : value)
  if (!value || Number.isNaN(date.getTime())) return ''
  return date.toLocaleString(locale.value === 'en' ? 'en-GB' : 'cs-CZ', { dateStyle: 'short', timeStyle: 'short' })
}

onMounted(load)
onBeforeUnmount(() => {
  closePreview()
  clearTimeout(pollTimer)
  clearInterval(clockTimer)
})
</script>

<template>
  <section class="stack">
    <p v-if="flash.text" class="note" :class="{ 'note--error': flash.error }" role="status">{{ flash.text }}</p>
    <p v-if="error" class="note note--error">{{ error }}</p>
    <p v-else-if="loading && !health" class="sub">{{ t('admin.loading') }}</p>

    <template v-if="health">
      <section class="card block">
        <h2 class="section-title">{{ t('admin.notice.title') }}</h2>
        <p class="sub small">{{ t('admin.notice.help') }}</p>
        <textarea v-model="notice" rows="3" :placeholder="t('admin.notice.placeholder')" />
        <div class="actions">
          <button type="button" class="btn btn--sm" :disabled="busy === 'notice' || !notice.trim() || notice.trim() === savedNotice" @click="saveNotice">
            {{ t('admin.notice.save') }}
          </button>
          <button v-if="savedNotice" type="button" class="btn btn--ghost btn--sm" :disabled="busy === 'notice'" @click="removeNotice">
            {{ t('admin.notice.remove') }}
          </button>
        </div>
      </section>

      <section class="card block">
        <div class="bar">
          <h2 class="section-title">{{ t('admin.mon.title') }}</h2>
          <button type="button" class="btn btn--ghost btn--sm" :disabled="loading" @click="load">{{ t('admin.refresh') }}</button>
        </div>
        <ul class="health">
          <li><span class="dot" :style="{ '--c': statusColor(health.fastLane?.alive ? 'OK' : 'VYPADEK') }" />{{ t('admin.mon.fastLane') }}</li>
          <li><span class="dot" :style="{ '--c': statusColor(health.slowLane?.alive ? 'OK' : 'VYPADEK') }" />{{ t('admin.mon.slowLane') }}</li>
          <li class="sub small">{{ t('admin.mon.started', { time: formatDate(health.startedAt) }) }}</li>
          <li class="sub small">{{ t('admin.mon.lastTick', { time: formatDate(health.lastTickAt) }) }}</li>
        </ul>
        <div class="actions">
          <button type="button" class="btn btn--ghost btn--sm" :disabled="busy === 'rebaselineAll'" @click="retakeAll">{{ t('admin.mon.rebaselineAll') }}</button>
          <button type="button" class="btn btn--ghost btn--sm" :disabled="busy === 'recycle'" @click="recycle">{{ t('admin.mon.recycle') }}</button>
        </div>

        <ul class="libs">
          <li v-for="lib in sortedLibraries" :key="lib.id" class="lib">
            <div class="lib-row">
              <span class="dot" :style="{ '--c': statusColor(lib.status) }" />
              <div class="lib-name">
                <strong>{{ lib.shortName || lib.name }}</strong>
                <span class="sub tiny">
                  {{ lib.enabled === false ? t('admin.mon.disabled') : lib.baseline?.capturedAt ? t('admin.mon.baselineAt', { time: formatDate(lib.baseline.capturedAt) }) : t('admin.mon.noBaseline') }}
                </span>
              </div>
              <div class="lib-actions">
                <button type="button" class="btn btn--ghost btn--sm" :disabled="jobActive(lib.id)" @click="measure(lib)">
                  {{ jobActive(lib.id) ? t('admin.mon.measuring') : t('admin.mon.measure') }}
                </button>
                <button type="button" class="btn btn--ghost btn--sm" :disabled="busy === `rebaseline:${lib.id}`" @click="retake(lib)">{{ t('admin.mon.rebaseline') }}</button>
                <button
                  v-if="lib.baseline?.capturedAt"
                  type="button"
                  class="btn btn--ghost btn--sm"
                  :aria-expanded="preview.id === lib.id"
                  :disabled="busy === `preview:${lib.id}`"
                  @click="togglePreview(lib)"
                >
                  {{ preview.id === lib.id ? t('admin.mon.hideBaseline') : t('admin.mon.showBaseline') }}
                </button>
              </div>
            </div>
            <p v-if="jobs[lib.id]" class="job" :class="`job--${jobs[lib.id].state}`" role="status" aria-live="polite">
              <span v-if="jobActive(lib.id)" class="spinner" aria-hidden="true"></span>
              <span v-else-if="jobs[lib.id].state === 'done'" class="dot" :style="{ '--c': statusColor(jobs[lib.id].result.status) }" aria-hidden="true" />
              {{ jobText(lib.id) }}
            </p>
            <img v-if="preview.id === lib.id" :src="preview.url" class="shot" :alt="t('admin.mon.baselineAlt', { name: lib.shortName || lib.name })" />
          </li>
        </ul>
      </section>

      <section class="card block">
        <h2 class="section-title">{{ t('admin.logs.title') }}</h2>
        <p class="sub small">{{ t('admin.logs.help') }}</p>
        <div class="log-form">
          <input v-model="logDate" type="date" :aria-label="t('admin.logs.date')" />
          <select v-model="logKind" :aria-label="t('admin.logs.kind')">
            <option value="jsonl">{{ t('admin.logs.jsonl') }}</option>
            <option value="text">{{ t('admin.logs.text') }}</option>
          </select>
          <button type="button" class="btn btn--sm" :disabled="busy === 'log' || !logDate" @click="download">{{ t('admin.logs.download') }}</button>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.block { padding: 18px 20px; display: grid; gap: 12px; }
.bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; }
textarea, input, select {
  font: inherit;
  font-size: 15px;
  padding: 8px 10px;
  border: 1px solid var(--border-strong);
  border-radius: var(--r);
  background: var(--bg);
  color: var(--text);
}
textarea { resize: vertical; }
.health { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 8px 20px; align-items: center; font-size: 14.5px; }
.health li { display: inline-flex; align-items: center; gap: 8px; }
.libs { list-style: none; padding: 0; margin: 4px 0 0; border-top: 1px solid var(--border); }
.lib { border-bottom: 1px solid var(--border); padding: 10px 0; display: grid; gap: 10px; }
.lib-row { display: flex; align-items: center; gap: 12px; }
.job { display: flex; align-items: center; gap: 8px; margin: 0; padding: 8px 10px; border-radius: var(--r-sm); font-size: 14px; background: var(--bg-light); color: var(--text-2); }
.job--done { background: var(--lic-public-bg); color: var(--lic-public-fg); }
.job--cooldown, .job--timeout { background: var(--lic-dnnt-bg); color: var(--lic-dnnt-fg); }
.job--error { background: var(--lic-library-bg); color: var(--lic-library-fg); }
.job .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--c); flex: 0 0 auto; }
.spinner { width: 14px; height: 14px; flex: 0 0 auto; border-radius: 50%; border: 2px solid color-mix(in srgb, var(--primary) 25%, transparent); border-top-color: var(--primary); animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .spinner { animation-duration: 2.4s; } }
.lib-name { display: grid; flex: 1 1 auto; min-width: 0; }
.lib-actions { display: flex; flex-wrap: wrap; gap: 4px; justify-content: flex-end; }
.shot { max-width: 100%; border: 1px solid var(--border); border-radius: var(--r); }
.log-form { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.note--error { border-color: var(--down); color: var(--down); }
@media (max-width: 640px) {
  .lib-row { flex-wrap: wrap; }
  .lib-actions { width: 100%; justify-content: flex-start; padding-left: 22px; }
}
</style>
