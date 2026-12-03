<script setup>
import DocCard from './DocCard.vue'
import { useI18n } from '@/i18n'
import { useDocument } from '@/composables/useDocument.js'

defineProps({ hint: { type: String, default: '' } })
const { t } = useI18n()
const { link, state, document, notFound } = useDocument()
</script>

<template>
  <div class="docbox">
    <label class="lbl" for="doc-link"><b>{{ t('doc.label') }}</b> {{ hint }}</label>
    <input id="doc-link" v-model="link" type="url" inputmode="url" autocomplete="off" :placeholder="t('doc.placeholder')" />
    <p v-if="state.loading" class="sub small" role="status">{{ t('doc.loading') }}</p>
    <p v-else-if="notFound" class="sub small" role="status">{{ t('doc.notFound') }}</p>
    <p v-else-if="state.error" class="sub small" role="status">{{ t('doc.error') }}</p>
    <DocCard v-else-if="document" :document="document" />
  </div>
</template>

<style scoped>
.docbox { display: grid; gap: 10px; padding: 14px 16px; border-radius: var(--r); border: 1px dashed var(--border-strong); background: var(--bg); }
.lbl { font-size: 14px; color: var(--text-2); }
.lbl b { color: var(--text); font-weight: 500; }
input { padding: 9px 12px; border-radius: var(--r); border: 1px solid var(--border-strong); background: var(--bg); color: var(--text); font: inherit; font-size: 15px; width: 100%; }
input:focus { outline: 2px solid var(--primary); outline-offset: 0; border-color: var(--primary); }
</style>
