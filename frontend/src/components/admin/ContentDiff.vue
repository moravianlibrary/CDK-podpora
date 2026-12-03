<script setup>
import { computed } from 'vue'
import { defaultString, useI18n } from '@/i18n'
import { describeChange } from '@/content/labels.js'
import { wordDiff } from '@/content/diff.js'

const props = defineProps({ changes: { type: Array, required: true } })
const { t } = useI18n()
const shorten = (text, max = 60) => (text.length > max ? `${text.slice(0, max - 1)}…` : text)

const items = computed(() => props.changes.map((change) => ({
  ...change,
  title: change.kind === 'strings'
    ? t('edit.change.string', { text: shorten(defaultString('cs', change.key) ?? change.key) })
    : describeChange(t, change),
  parts: change.before === change.after ? null : wordDiff(change.before, change.after),
})))
</script>

<template>
  <div class="diff">
    <p v-if="!items.length" class="sub small">{{ t('admin.content.noDiff') }}</p>
    <article v-for="(item, index) in items" :key="index" class="item">
      <header class="head">
        <b>{{ item.title }}</b>
        <span v-if="item.locale" class="pill">{{ item.locale.toUpperCase() }}</span>
        <span v-if="item.afterDefault" class="sub tiny">{{ t('admin.content.backToDefault') }}</span>
        <span v-else-if="item.beforeDefault" class="sub tiny">{{ t('admin.content.fromDefault') }}</span>
      </header>
      <p v-if="item.parts" class="text" :class="{ lines: item.kind === 'topics' }">
        <template v-for="(part, i) in item.parts" :key="i">
          <del v-if="part.type === 'del'">{{ part.text }}</del>
          <ins v-else-if="part.type === 'add'">{{ part.text }}</ins>
          <span v-else>{{ part.text }}</span>
        </template>
      </p>
      <template v-else-if="item.kind === 'blocks'">
        <p class="sub small">{{ t('admin.content.formatOnly') }}</p>
        <div class="sides">
          <div><span class="sub tiny">{{ t('admin.content.before') }}</span><div class="md side" v-html="item.beforeHtml"></div></div>
          <div><span class="sub tiny">{{ t('admin.content.after') }}</span><div class="md side" v-html="item.afterHtml"></div></div>
        </div>
      </template>
    </article>
  </div>
</template>

<style scoped>
.diff { display: grid; gap: 10px; padding: 4px 0 2px; }
.item { display: grid; gap: 6px; padding: 10px 12px; border: 1px solid var(--border); border-radius: var(--r-sm); background: var(--bg); }
.head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 8px; }
.text { margin: 0; font-size: 14.5px; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere; }
.text.lines { font-size: 14px; }
del { background: var(--lic-library-bg); color: var(--lic-library-fg); text-decoration: line-through; border-radius: 3px; padding: 0 1px; }
ins { background: var(--lic-public-bg); color: var(--lic-public-fg); text-decoration: none; border-radius: 3px; padding: 0 1px; }
.sides { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.side { padding: 8px; border: 1px solid var(--border); border-radius: var(--r-sm); background: var(--bg-light); font-size: 14px; max-width: none; }
@media (max-width: 640px) { .sides { grid-template-columns: 1fr; } }
</style>
