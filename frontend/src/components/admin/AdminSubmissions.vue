<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useI18n } from '@/i18n'
import { getFormDefinition } from '@/data/forms.js'
import { listSubmissions, resolveSubmission } from '@/api/adminApi.js'
import { useAdminError } from '@/composables/useAdminError.js'

const props = defineProps({ resolver: { type: String, default: '' } })

const { t, locale } = useI18n()
const errorText = useAdminError()

const submissions = ref([])
const loading = ref(false)
const error = ref('')
const resolving = reactive({ id: '', resolver: '', method: '', error: '', saving: false })

async function load() {
  loading.value = true
  error.value = ''
  try {
    submissions.value = await listSubmissions()
  } catch (err) {
    error.value = errorText(err)
  } finally {
    loading.value = false
  }
}

function formTitle(slug) {
  const definition = getFormDefinition(slug)
  return t(definition?.title || definition?.name || slug)
}

function fieldLabel(slug, key) {
  const field = getFormDefinition(slug)?.fields?.find((item) => item.key === key)
  return field?.label ? t(field.label) : key
}

const formatValue = (value) => (Array.isArray(value) ? value.join(', ') : value)

function formatDate(value) {
  const date = new Date(value)
  if (!value || Number.isNaN(date.getTime())) return value || ''
  return date.toLocaleString(locale.value === 'en' ? 'en-GB' : 'cs-CZ')
}

function startResolve(id) {
  Object.assign(resolving, { id, resolver: props.resolver, method: '', error: '', saving: false })
}

async function confirmResolve() {
  const resolver = resolving.resolver.trim()
  const method = resolving.method.trim()
  if (!resolver || !method) {
    resolving.error = t('admin.fillBothFields')
    return
  }
  resolving.saving = true
  resolving.error = ''
  try {
    await resolveSubmission(resolving.id, resolver, method)
    submissions.value = submissions.value.filter((item) => item.submission_id !== resolving.id)
    resolving.id = ''
  } catch (err) {
    resolving.error = errorText(err)
  } finally {
    resolving.saving = false
  }
}

onMounted(load)
</script>

<template>
  <section class="stack">
    <div class="bar">
      <p class="sub">{{ loading ? t('admin.loading') : t('admin.openCount', { count: submissions.length }) }}</p>
      <button type="button" class="btn btn--ghost btn--sm" :disabled="loading" @click="load">{{ t('admin.refresh') }}</button>
    </div>

    <p v-if="error" class="note note--error">{{ error }}</p>
    <p v-else-if="!loading && !submissions.length" class="card empty">{{ t('admin.allResolved') }}</p>

    <article v-for="item in submissions" :key="item.submission_id" class="card item">
      <header class="item-head">
        <div>
          <h2 class="item-title">{{ formTitle(item.form) }}</h2>
          <p class="sub tiny">{{ formatDate(item.submitted_at) }}</p>
        </div>
        <button v-if="resolving.id !== item.submission_id" type="button" class="btn btn--sm" @click="startResolve(item.submission_id)">
          {{ t('admin.resolved') }}
        </button>
      </header>

      <dl class="fields">
        <template v-for="(value, key) in item.data" :key="key">
          <dt>{{ fieldLabel(item.form, key) }}</dt>
          <dd>{{ formatValue(value) }}</dd>
        </template>
      </dl>

      <form v-if="resolving.id === item.submission_id" class="resolve" @submit.prevent="confirmResolve">
        <label>
          <span>{{ t('admin.resolverLabel') }}</span>
          <input v-model="resolving.resolver" type="text" required />
        </label>
        <label>
          <span>{{ t('admin.resolutionMethodLabel') }}</span>
          <textarea v-model="resolving.method" rows="2" required />
        </label>
        <p v-if="resolving.error" class="note note--error">{{ resolving.error }}</p>
        <div class="actions">
          <button type="submit" class="btn btn--sm" :disabled="resolving.saving">
            {{ resolving.saving ? t('admin.saving') : t('admin.confirm') }}
          </button>
          <button type="button" class="btn btn--ghost btn--sm" :disabled="resolving.saving" @click="resolving.id = ''">
            {{ t('admin.cancel') }}
          </button>
        </div>
      </form>
    </article>
  </section>
</template>

<style scoped>
.bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.empty { padding: 20px; }
.item { padding: 18px 20px; display: grid; gap: 14px; }
.item-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.item-title { font-size: 16px; font-weight: 600; }
.fields { display: grid; grid-template-columns: minmax(140px, 220px) 1fr; gap: 6px 16px; margin: 0; font-size: 14.5px; }
.fields dt { color: var(--text-3); }
.fields dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.resolve { display: grid; gap: 10px; padding-top: 14px; border-top: 1px solid var(--border); }
.resolve label { display: grid; gap: 4px; font-size: 14px; }
.resolve input, .resolve textarea {
  font: inherit;
  padding: 8px 10px;
  border: 1px solid var(--border-strong);
  border-radius: var(--r);
  background: var(--bg);
  color: var(--text);
}
.actions { display: flex; gap: 8px; }
.note--error { border-color: var(--down); color: var(--down); }
@media (max-width: 600px) {
  .fields { grid-template-columns: 1fr; }
  .fields dd { margin-bottom: 6px; }
}
</style>
