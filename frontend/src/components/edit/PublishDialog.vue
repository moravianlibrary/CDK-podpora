<script setup>
import { onMounted, ref } from 'vue'
import { useI18n } from '@/i18n'
import { closePanel, draftChanges, publishDraft } from '@/content/store.js'
import { describeChange } from '@/content/labels.js'
import { useAdminError } from '@/composables/useAdminError.js'

const emit = defineEmits(['published'])
const { t } = useI18n()
const errorText = useAdminError()

const note = ref('')
const busy = ref(false)
const message = ref(null)
const dialog = ref(null)

onMounted(() => dialog.value?.querySelector('input')?.focus())

async function confirm() {
  busy.value = true
  message.value = null
  try {
    const result = await publishDraft(note.value.trim())
    if (result.ok) {
      emit('published')
      closePanel()
    } else if (result.conflict) {
      message.value = { type: 'warn', text: t('edit.publish.conflict') }
    }
  } catch (error) {
    const detail = error?.status === 400 && error.message ? error.message : errorText(error)
    message.value = { type: 'error', text: t('edit.publish.error', { detail }) }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="backdrop" @click.self="closePanel">
    <div ref="dialog" class="modal" role="dialog" aria-modal="true" aria-labelledby="publish-title" @keydown.esc="closePanel">
      <h2 id="publish-title">{{ t('edit.publish.title') }}</h2>
      <p class="sub small">{{ t('edit.publish.intro') }}</p>
      <ul class="changes">
        <li v-for="(change, index) in draftChanges" :key="index">
          {{ describeChange(t, change) }}
          <span v-if="change.locale" class="sub tiny">{{ change.locale.toUpperCase() }}</span>
          <span v-if="change.reset" class="sub tiny">· {{ t('edit.change.reset') }}</span>
        </li>
      </ul>
      <label class="note">
        <span class="sub small">{{ t('edit.publish.note') }}</span>
        <input v-model="note" class="ed-input" type="text" maxlength="200" :placeholder="t('edit.publish.notePlaceholder')" @keydown.enter="confirm" />
      </label>
      <p v-if="message" class="msg" :class="message.type" role="alert">{{ message.text }}</p>
      <div class="modal-actions">
        <button type="button" class="btn btn--ghost" :disabled="busy" @click="closePanel">{{ t('edit.publish.cancel') }}</button>
        <button type="button" class="btn" :disabled="busy || !draftChanges.length" @click="confirm">
          {{ busy ? t('edit.publish.busy') : t('edit.publish.confirm') }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.backdrop { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; padding: 16px; z-index: 210; }
.modal { background: var(--bg); border-radius: var(--r); padding: 24px; width: min(520px, 100%); max-height: calc(100vh - 32px); overflow: auto; display: grid; gap: 14px; box-shadow: var(--shadow); }
.modal h2 { font-size: 20px; font-weight: 600; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
.changes { margin: 0; padding-left: 20px; display: grid; gap: 4px; font-size: 14.5px; max-height: 240px; overflow: auto; }
.note { display: grid; gap: 4px; }
.msg { font-size: 14px; padding: 10px 12px; border-radius: var(--r-sm); }
.msg.error { background: var(--lic-library-bg); color: var(--lic-library-fg); }
.msg.warn { background: var(--lic-dnnt-bg); color: var(--lic-dnnt-fg); }
</style>
