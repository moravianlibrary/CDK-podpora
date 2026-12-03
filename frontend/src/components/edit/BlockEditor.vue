<script setup>
import { computed, ref } from 'vue'
import RichTextEditor from './richText/RichTextEditor.vue'
import { canonicalHtml } from './richText/extensions.js'
import { useI18n } from '@/i18n'
import { isStoredHtml, renderMarkdown, toEditorHtml } from '@/content/markdown.js'
import { LOCALES, isOverridden, override, setDraft } from '@/content/store.js'
import { blockKey, defaultBlock } from '@/composables/useMarkdownBlocks.js'
import { pageTitleKey } from '@/content/labels.js'

const props = defineProps({
  file: { type: String, required: true },
  label: { type: String, required: true },
})

const { t, locale: siteLocale } = useI18n()
const locale = ref(siteLocale.value)
const key = computed(() => blockKey(props.file, props.label))

const toEditor = (html) => canonicalHtml(toEditorHtml(html))
const defaults = {}
const defaultHtml = (loc) => (defaults[loc] ??= toEditor(renderMarkdown(defaultBlock(loc, props.file, props.label) ?? '')))
const editedHtml = (value) => toEditor(isStoredHtml(value) ? value : renderMarkdown(value))

const html = computed(() => {
  const edited = override('blocks', locale.value, key.value)
  return edited === null ? defaultHtml(locale.value) : editedHtml(edited)
})

const update = (value) => setDraft('blocks', locale.value, key.value, value, defaultHtml(locale.value))
const reset = () => setDraft('blocks', locale.value, key.value, null, defaultHtml(locale.value))
const edited = computed(() => isOverridden('blocks', locale.value, key.value))
</script>

<template>
  <div class="be">
    <p class="sub small">{{ t('edit.block.section', { page: t(pageTitleKey(file)), label }) }}</p>
    <div class="ed-tabs" role="tablist">
      <button
        v-for="loc in LOCALES"
        :key="loc"
        type="button"
        role="tab"
        class="ed-tab"
        :aria-selected="locale === loc"
        @click="locale = loc"
      >
        {{ t(`edit.lang.${loc}`) }}
        <span v-if="isOverridden('blocks', loc, key)" class="pill">{{ t('edit.edited') }}</span>
      </button>
    </div>
    <RichTextEditor
      :key="locale"
      :model-value="html"
      :lang="locale"
      :label="t('edit.block.title')"
      @update:model-value="update"
    />
    <p class="sub tiny">{{ t('edit.block.livePreview') }}</p>
    <div v-if="edited"><button type="button" class="link-btn" @click="reset">{{ t('edit.reset') }}</button></div>
  </div>
</template>

<style scoped>
.be { display: grid; gap: 10px; }
</style>
