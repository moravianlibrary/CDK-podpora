<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import StringField from './StringField.vue'
import { defaultMessages, editableStringKeys, isEditableString, useI18n } from '@/i18n'
import { LOCALES, override, stringsUsedOn } from '@/content/store.js'

const SEARCH_LIMIT = 40

const { t } = useI18n()
const route = useRoute()

const onPage = stringsUsedOn(route.path).filter((key) => isEditableString(key) && key in defaultMessages.cs)

const query = ref('')
const textOf = (key, locale) => (override('strings', locale, key) ?? defaultMessages[locale]?.[key] ?? '').toLowerCase()
const matches = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (q.length < 2) return []
  return editableStringKeys().filter((key) => LOCALES.some((locale) => textOf(key, locale).includes(q)))
})
</script>

<template>
  <div class="se">
    <label class="se-search">
      <span class="ed-section-title">{{ t('edit.strings.search') }}</span>
      <input v-model="query" class="ed-input" type="search" :placeholder="t('edit.strings.searchPlaceholder')" />
    </label>

    <template v-if="query.trim().length >= 2">
      <p v-if="!matches.length" class="sub small">{{ t('edit.strings.none') }}</p>
      <div v-else>
        <StringField v-for="key in matches.slice(0, SEARCH_LIMIT)" :id="key" :key="key" />
        <p v-if="matches.length > SEARCH_LIMIT" class="sub tiny">{{ t('edit.strings.more', { count: SEARCH_LIMIT }) }}</p>
      </div>
    </template>

    <template v-else>
      <div class="ed-section-title">{{ t('edit.strings.onPage') }}</div>
      <div>
        <StringField v-for="key in onPage" :id="key" :key="key" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.se { display: grid; gap: 12px; }
.se-search { display: grid; gap: 6px; }
</style>
