<script setup>
import { computed } from 'vue'
import { defaultString, useI18n } from '@/i18n'
import { LOCALES, isOverridden, override, setDraft } from '@/content/store.js'

const props = defineProps({
  id: { type: String, required: true },
  label: { type: String, default: '' },
})

const { t } = useI18n()

const value = (locale) => override('strings', locale, props.id) ?? defaultString(locale, props.id) ?? ''
const update = (locale, text) => setDraft('strings', locale, props.id, text, defaultString(locale, props.id))
const reset = () => LOCALES.forEach((locale) => setDraft('strings', locale, props.id, null, defaultString(locale, props.id)))

const edited = computed(() => LOCALES.some((locale) => isOverridden('strings', locale, props.id)))
const multiline = computed(() => LOCALES.some((locale) => (defaultString(locale, props.id) || '').length > 70))

function missingPlaceholders(locale) {
  const expected = (defaultString(locale, props.id) || '').match(/\{\w+\}/g) || []
  const text = value(locale)
  return [...new Set(expected)].filter((placeholder) => !text.includes(placeholder))
}
</script>

<template>
  <div class="sf" :class="{ edited }">
    <div class="sf-head">
      <span class="sf-label">{{ label || value('cs') || id }}</span>
      <span v-if="edited" class="pill">{{ t('edit.edited') }}</span>
      <button v-if="edited" type="button" class="link-btn" @click="reset">{{ t('edit.reset') }}</button>
    </div>
    <label v-for="locale in LOCALES" :key="locale" class="sf-row">
      <span class="sf-lang">{{ locale.toUpperCase() }}</span>
      <textarea
        v-if="multiline"
        class="ed-input"
        rows="3"
        :lang="locale"
        :aria-label="`${label || id} – ${t(`edit.lang.${locale}`)}`"
        :value="value(locale)"
        @input="update(locale, $event.target.value)"
      ></textarea>
      <input
        v-else
        class="ed-input"
        type="text"
        :lang="locale"
        :aria-label="`${label || id} – ${t(`edit.lang.${locale}`)}`"
        :value="value(locale)"
        @input="update(locale, $event.target.value)"
      />
      <span v-if="missingPlaceholders(locale).length" class="warn">
        {{ t('edit.placeholderMissing', { list: missingPlaceholders(locale).join(', ') }) }}
      </span>
    </label>
  </div>
</template>

<style scoped>
.sf { display: grid; gap: 6px; padding: 10px 0; border-top: 1px solid var(--border); }
.sf:first-child { border-top: 0; }
.sf-head { display: flex; align-items: baseline; gap: 8px; min-width: 0; }
.sf-label { flex: 1; min-width: 0; font-size: 13px; color: var(--text-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sf-row { display: grid; grid-template-columns: 26px 1fr; gap: 6px; align-items: start; }
.sf-lang { font-size: 11px; font-weight: 600; color: var(--text-3); padding-top: 9px; }
.warn { grid-column: 2; font-size: 12.5px; color: #9a5b00; }
</style>
