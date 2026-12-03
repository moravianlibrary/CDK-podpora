<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import DocCard from '@/components/help/DocCard.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useCdkUser } from '@/composables/useCdkUser.js'
import { useDocument } from '@/composables/useDocument.js'
import { getDefaultForm, getFormDefinition } from '@/data/forms.js'

const { t } = useI18n()
const route = useRoute()
const { user } = useCdkUser()
const { link, state: docState, document, notFound } = useDocument()

const MAX_REPEATABLE_ITEMS = 15
const HTTP_URL_PATTERN = 'https?://.+'

const requested = computed(() => route.params.slug || route.query.name || route.query.form || '')
const resolution = computed(() => {
  const matched = getFormDefinition(requested.value)
  return matched
    ? { definition: matched, found: true }
    : { definition: getDefaultForm(), found: false }
})
const activeForm = computed(() => resolution.value.definition)
usePageTitle(() => (activeForm.value ? t(activeForm.value.title) : ''))

const unknownFormRequested = computed(() => Boolean(requested.value) && !resolution.value.found)
const backTo = computed(() => {
  const from = Array.isArray(route.query.from) ? route.query.from[0] : route.query.from
  // "//host" and "/\host" would be links to another site.
  return typeof from === 'string' && /^\/(?![/\\])/.test(from) ? from : '/'
})

const formState = reactive({})
const prefilledFromUser = ref(false)
const submitting = ref(false)
const verifying = ref(false)
const feedback = reactive({ visible: false, type: 'success', message: '' })
const feedbackDialog = ref(null)

watch(() => feedback.visible, async (visible) => {
  await nextTick()
  const dialog = feedbackDialog.value
  if (!dialog) return
  if (visible && !dialog.open) dialog.showModal()
  else if (!visible && dialog.open) dialog.close()
})

class SubmitError extends Error {}
function responseError(status) {
  if (status === 429) return t('form.rateLimited')
  if (status === 413) return t('form.tooLarge')
  if (status === 400 || status === 422) return t('form.invalid')
  return t('form.genericError')
}

const isDocField = (field) => field.key === 'documentUrl'

function resetFormState(form) {
  Object.keys(formState).forEach((key) => delete formState[key])
  form?.fields?.forEach((field) => {
    const initial = isDocField(field) ? link.value.trim() : field.defaultValue ?? ''
    formState[field.key] = field.repeatable ? [initial] : initial
  })
  applyUser()
}

function applyUser() {
  if (!user.value) return
  let applied = false
  if ('name' in formState && !formState.name && user.value.name) {
    formState.name = user.value.name
    applied = true
  }
  if ('email' in formState && !formState.email && user.value.email) {
    formState.email = user.value.email
    applied = true
  }
  if (applied) prefilledFromUser.value = true
}

watch(activeForm, (form) => resetFormState(form), { immediate: true })
watch(user, applyUser)

const docFieldValue = computed(() => {
  const value = formState.documentUrl
  return Array.isArray(value) ? value[0] : value
})
watch(docFieldValue, (value) => {
  if (typeof value === 'string' && value !== link.value) link.value = value
})

function serializePayload(form) {
  const payload = { formName: form.slug, formSlug: form.slug }
  form.fields.forEach((field) => {
    if (field.repeatable) {
      const values = Array.isArray(formState[field.key]) ? formState[field.key] : [formState[field.key]]
      payload[field.key] = values
        .map((value) => (typeof value === 'string' ? value.trim() : value))
        .filter((value) => value !== '' && value != null)
    } else {
      const value = formState[field.key]
      payload[field.key] = typeof value === 'string' ? value.trim() : value
    }
  })
  return payload
}

function statusUrl(endpoint, submissionId) {
  const url = new URL(endpoint, window.location.origin)
  url.pathname = url.pathname.replace(/\/submit$/, `/submission-status/${encodeURIComponent(submissionId)}`)
  url.search = ''
  return url.toString()
}

async function submit() {
  const form = activeForm.value
  if (!form || submitting.value) return
  submitting.value = true
  verifying.value = false
  try {
    const response = await fetch(form.endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(serializePayload(form)),
    }).catch(() => { throw new SubmitError(t('form.offline')) })
    if (!response.ok) throw new SubmitError(responseError(response.status))
    const data = await response.json().catch(() => null)
    const submissionId = data?.submission_id
    if (!submissionId) throw new SubmitError(t('form.missingId'))

    verifying.value = true
    const check = await fetch(statusUrl(form.endpoint, submissionId)).catch(() => null)
    if (!check?.ok) throw new SubmitError(t('form.verifyResponseError'))
    const status = await check.json().catch(() => ({}))
    if (!status?.exists) throw new SubmitError(t('form.verifyFailed'))

    resetFormState(form)
    Object.assign(feedback, { visible: true, type: 'success', message: t('form.submitSuccessModal') })
  } catch (error) {
    Object.assign(feedback, {
      visible: true,
      type: 'error',
      message: error instanceof SubmitError ? error.message : t('form.genericError'),
    })
  } finally {
    submitting.value = false
    verifying.value = false
  }
}

const inputType = (field) => field.type || 'text'

function addItem(field) {
  const list = formState[field.key]
  if (Array.isArray(list) && list.length < MAX_REPEATABLE_ITEMS) list.push('')
}

function removeItem(field, index) {
  const list = formState[field.key]
  if (!Array.isArray(list)) return
  if (list.length === 1) list[0] = ''
  else list.splice(index, 1)
}

const busyLabel = computed(() => (verifying.value ? t('form.verifying') : t('form.submitting')))
</script>

<template>
  <div class="col">
    <router-link :to="backTo" class="back">{{ backTo === '/' ? t('common.allTopics') : t('common.backToAnswer') }}</router-link>

    <template v-if="activeForm">
      <div class="head">
        <h1 class="h-page">{{ t(activeForm.title) }}</h1>
        <p v-if="activeForm.intro" class="sub">{{ t(activeForm.intro) }}</p>
      </div>

      <div v-if="unknownFormRequested" class="note" style="--c: var(--warn)" role="status">
        {{ t('form.unknownFormBanner', { name: requested }) }}
      </div>
      <p v-if="prefilledFromUser" class="sub small">{{ t('login.prefilled') }}</p>

      <form class="form" @submit.prevent="submit">
        <div v-for="field in activeForm.fields" :key="field.key" class="field">
          <label :for="`field-${field.key}-0`">
            {{ t(field.label) }}
            <span v-if="field.required" class="req" aria-hidden="true">*</span>
            <span v-if="field.required" class="sr-only">{{ t('form.requiredField') }}</span>
          </label>

          <template v-if="field.repeatable">
            <div v-for="(value, index) in formState[field.key]" :key="`${field.key}-${index}`" class="repeat">
              <input
                :id="`field-${field.key}-${index}`"
                v-model="formState[field.key][index]"
                :type="inputType(field)"
                :pattern="inputType(field) === 'url' ? HTTP_URL_PATTERN : undefined"
                :title="inputType(field) === 'url' ? t('form.urlHint') : undefined"
                autocomplete="off"
                :required="field.required && index === 0"
                :placeholder="field.placeholder ? t(field.placeholder) : ''"
              />
              <button v-if="index > 0" type="button" class="icon-btn" @click="removeItem(field, index)">
                <span aria-hidden="true">−</span>
                <span class="sr-only">{{ t('form.removeField', { label: t(field.label) }) }}</span>
              </button>
            </div>
            <div class="repeat-actions">
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="formState[field.key].length >= MAX_REPEATABLE_ITEMS"
                @click="addItem(field)"
              >
                + {{ t('form.addField', { label: t(field.label) }) }}
              </button>
              <span v-if="formState[field.key].length >= MAX_REPEATABLE_ITEMS" class="sub small">
                {{ t('form.maxItems', { max: MAX_REPEATABLE_ITEMS }) }}
              </span>
            </div>
          </template>

          <textarea
            v-else-if="field.type === 'textarea'"
            :id="`field-${field.key}-0`"
            v-model="formState[field.key]"
            :rows="field.rows || 4"
            :required="field.required"
            :placeholder="field.placeholder ? t(field.placeholder) : ''"
          ></textarea>

          <select
            v-else-if="field.type === 'select'"
            :id="`field-${field.key}-0`"
            v-model="formState[field.key]"
            :required="field.required"
          >
            <option value="" disabled>{{ t('form.selectPlaceholder') }}</option>
            <option v-for="option in field.options" :key="option.value" :value="option.value">{{ t(option.label) }}</option>
          </select>

          <input
            v-else
            :id="`field-${field.key}-0`"
            v-model="formState[field.key]"
            :type="inputType(field)"
            :pattern="inputType(field) === 'url' ? HTTP_URL_PATTERN : undefined"
            :title="inputType(field) === 'url' ? t('form.urlHint') : undefined"
            :autocomplete="field.key === 'email' ? 'email' : field.key === 'name' ? 'name' : 'off'"
            :required="field.required"
            :placeholder="field.placeholder ? t(field.placeholder) : ''"
          />

          <template v-if="isDocField(field)">
            <small v-if="docState.loading" role="status">{{ t('doc.loading') }}</small>
            <small v-else-if="notFound" role="status">{{ t('doc.notFound') }}</small>
            <DocCard v-else-if="document" :document="document" />
            <small v-else>{{ t('doc.formHint') }}</small>
          </template>
        </div>

        <div>
          <button class="btn" type="submit" :disabled="submitting">
            {{ submitting ? busyLabel : t(activeForm.submitLabel || 'form.submit') }}
          </button>
          <span class="sr-only" role="status">{{ submitting ? (verifying ? t('form.verifyingSr') : t('form.submittingSr')) : '' }}</span>
        </div>
      </form>
    </template>

    <p v-else class="sub">{{ t('form.fallback') }}</p>
  </div>

  <dialog ref="feedbackDialog" class="modal" aria-labelledby="feedback-title" @close="feedback.visible = false">
    <h2 id="feedback-title">{{ feedback.type === 'success' ? t('form.sent') : t('form.error') }}</h2>
    <p>{{ feedback.message }}</p>
    <p v-if="feedback.type === 'error'" class="sub small">{{ t('form.keptNote') }}</p>
    <div class="modal-actions">
      <router-link v-if="feedback.type === 'success'" :to="backTo" class="btn btn--ghost">{{ t('form.backToAnswer') }}</router-link>
      <button type="button" class="btn" autofocus @click="feedback.visible = false">{{ t('form.close') }}</button>
    </div>
  </dialog>
</template>

<style scoped>
.head { display: grid; gap: 6px; }
.form { display: grid; gap: 16px; }
.field { display: grid; gap: 6px; }
.field label { font-size: 14px; font-weight: 500; color: var(--text); }
.req { color: var(--down); margin-left: 2px; }
.field input, .field textarea, .field select { padding: 10px 12px; border-radius: var(--r); border: 1px solid var(--border-strong); background: var(--bg); color: var(--text); font: inherit; font-size: 15px; width: 100%; }
.field textarea { resize: vertical; }
.field input:focus, .field textarea:focus, .field select:focus { outline: 2px solid var(--primary); outline-offset: 0; border-color: var(--primary); }
.field small { color: var(--text-3); font-size: 13px; }
.repeat { display: flex; gap: 8px; }
.repeat-actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.icon-btn { flex: 0 0 auto; width: 40px; border-radius: var(--r); border: 1px solid var(--border-strong); background: var(--bg); cursor: pointer; font-size: 18px; }
.modal { background: var(--bg); color: var(--text-2); border: 0; border-radius: var(--r); padding: 24px; width: min(440px, calc(100% - 32px)); box-shadow: var(--shadow); }
.modal[open] { display: grid; gap: 14px; }
.modal::backdrop { background: var(--overlay); }
.modal h2 { font-size: 20px; font-weight: 600; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
</style>
