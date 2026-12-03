<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import { editorExtensions } from './extensions.js'
import { useI18n } from '@/i18n'
import { isValidLink, linkTargets } from '@/content/linkTargets.js'

const props = defineProps({
  modelValue: { type: String, default: '' },
  lang: { type: String, default: 'cs' },
  label: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const { t } = useI18n()

const editor = useEditor({
  content: props.modelValue,
  extensions: editorExtensions(),
  editorProps: {
    attributes: { class: 'md rte-content', lang: props.lang, 'aria-label': props.label, 'aria-multiline': 'true', role: 'textbox' },
  },
  onUpdate: ({ editor: instance }) => emit('update:modelValue', instance.getHTML()),
})

watch(() => props.modelValue, (value) => {
  const instance = editor.value
  if (instance && value !== instance.getHTML()) instance.commands.setContent(value || '', { emitUpdate: false })
})

const run = (fn) => () => fn(editor.value.chain().focus()).run()
const active = (name, attrs) => Boolean(editor.value?.isActive(name, attrs))

const tools = computed(() => [
  { id: 'bold', label: t('edit.rte.bold'), text: 'B', style: 'font-weight:700', on: active('bold'), act: run((c) => c.toggleBold()) },
  { id: 'italic', label: t('edit.rte.italic'), text: 'I', style: 'font-style:italic', on: active('italic'), act: run((c) => c.toggleItalic()) },
  { id: 'heading', label: t('edit.rte.heading'), text: t('edit.rte.headingShort'), on: active('heading', { level: 3 }), act: run((c) => c.toggleHeading({ level: 3 })) },
  { id: 'bullets', label: t('edit.rte.bullets'), text: '•', on: active('bulletList'), act: run((c) => c.toggleBulletList()) },
  { id: 'numbers', label: t('edit.rte.numbers'), text: '1.', on: active('orderedList'), act: run((c) => c.toggleOrderedList()) },
])

const CUSTOM = '__custom__'
const targets = computed(() => linkTargets(t))
const panel = reactive({ type: null, to: '', label: '', custom: false, editing: false })
const firstField = ref(null)

function openPanel(type) {
  const instance = editor.value
  const editing = type === 'button' ? instance.isActive('ctaButton') : instance.isActive('link')
  const attrs = editing ? instance.getAttributes(type === 'button' ? 'ctaButton' : 'link') : {}
  const to = attrs.href || ''
  Object.assign(panel, {
    type,
    editing,
    to,
    label: type === 'button' ? attrs.label || '' : '',
    custom: Boolean(to) && !targets.value.some((target) => target.to === to),
  })
  setTimeout(() => firstField.value?.focus())
}

const closePanel = () => { panel.type = null }
const blockSelected = () => Boolean(editor.value?.state.selection.node)
const needsLinkText = computed(() =>
  panel.type === 'link' && !panel.editing && (editor.value?.state.selection.empty || blockSelected()))
const canApply = computed(() =>
  isValidLink(panel.to) && (panel.type !== 'button' || panel.label.trim()) && (!needsLinkText.value || panel.label.trim()),
)

function chooseTarget(value) {
  if (value === CUSTOM) {
    panel.custom = true
    panel.to = ''
  } else {
    panel.custom = false
    panel.to = value
    if (panel.type === 'button' && !panel.label.trim()) {
      panel.label = targets.value.find((target) => target.to === value)?.label || ''
    }
  }
}

function apply() {
  if (!canApply.value) return
  const chain = editor.value.chain().focus()
  const href = panel.to.trim()
  if (panel.type === 'button') {
    const attrs = { href, label: panel.label.trim() }
    if (panel.editing) chain.updateAttributes('ctaButton', attrs).run()
    else chain.insertContent({ type: 'ctaButton', attrs }).run()
  } else if (needsLinkText.value) {
    const text = { type: 'text', text: panel.label.trim(), marks: [{ type: 'link', attrs: { href } }] }
    if (blockSelected()) chain.insertContentAt(editor.value.state.selection.to, { type: 'paragraph', content: [text] }).run()
    else chain.insertContent(text).run()
  } else {
    chain.extendMarkRange('link').setLink({ href }).run()
  }
  closePanel()
}

function remove() {
  const chain = editor.value.chain().focus()
  if (panel.type === 'button') chain.deleteSelection().run()
  else chain.extendMarkRange('link').unsetLink().run()
  closePanel()
}
</script>

<template>
  <div v-if="editor" class="rte">
    <div class="rte-bar" role="toolbar" :aria-label="t('edit.rte.toolbar')">
      <button
        v-for="tool in tools"
        :key="tool.id"
        type="button"
        class="rte-btn"
        :class="{ on: tool.on }"
        :aria-pressed="tool.on"
        :aria-label="tool.label"
        :title="tool.label"
        @click="tool.act()"
      >
        <span :style="tool.style">{{ tool.text }}</span>
      </button>
      <span class="rte-sep" aria-hidden="true"></span>
      <button type="button" class="rte-btn wide" :class="{ on: active('link') }" @click="openPanel('link')">{{ t('edit.rte.link') }}</button>
      <button type="button" class="rte-btn wide" :class="{ on: active('ctaButton') }" @click="openPanel('button')">{{ t('edit.rte.button') }}</button>
      <span class="rte-sep" aria-hidden="true"></span>
      <button type="button" class="rte-btn" :aria-label="t('edit.rte.undo')" :title="t('edit.rte.undo')" :disabled="!editor.can().undo()" @click="run((c) => c.undo())()">↶</button>
      <button type="button" class="rte-btn" :aria-label="t('edit.rte.redo')" :title="t('edit.rte.redo')" :disabled="!editor.can().redo()" @click="run((c) => c.redo())()">↷</button>
    </div>

    <form v-if="panel.type" class="rte-panel" @submit.prevent="apply" @keydown.esc.stop="closePanel">
      <b class="small">{{ panel.type === 'button' ? t('edit.rte.buttonTitle') : t('edit.rte.linkTitle') }}</b>
      <label v-if="panel.type === 'button' || needsLinkText" class="rte-field">
        <span>{{ panel.type === 'button' ? t('edit.rte.buttonText') : t('edit.rte.linkText') }}</span>
        <input ref="firstField" v-model="panel.label" class="ed-input" type="text" />
      </label>
      <label class="rte-field">
        <span>{{ t('edit.rte.target') }}</span>
        <select
          :ref="panel.type === 'link' && !needsLinkText ? 'firstField' : undefined"
          class="ed-input"
          :value="panel.custom ? CUSTOM : panel.to"
          @change="chooseTarget($event.target.value)"
        >
          <option value="" disabled>{{ t('edit.rte.choose') }}</option>
          <option v-for="target in targets" :key="target.to" :value="target.to">{{ target.label }}</option>
          <option :value="CUSTOM">{{ t('edit.topics.customLink') }}</option>
        </select>
      </label>
      <label v-if="panel.custom" class="rte-field">
        <input v-model.trim="panel.to" class="ed-input" :class="{ invalid: panel.to && !isValidLink(panel.to) }" type="text" placeholder="https://…" />
        <span class="sub tiny">{{ panel.to && !isValidLink(panel.to) ? t('edit.topics.invalidLink') : t('edit.topics.customHint') }}</span>
      </label>
      <div class="rte-actions">
        <button v-if="panel.editing" type="button" class="link-btn danger" @click="remove">
          {{ panel.type === 'button' ? t('edit.rte.removeButton') : t('edit.rte.removeLink') }}
        </button>
        <span class="grow"></span>
        <button type="button" class="btn btn--sm btn--ghost" @click="closePanel">{{ t('edit.publish.cancel') }}</button>
        <button type="submit" class="btn btn--sm" :disabled="!canApply">{{ panel.editing ? t('edit.rte.save') : t('edit.rte.insert') }}</button>
      </div>
    </form>

    <EditorContent :editor="editor" class="rte-body" />
  </div>
</template>

<style scoped>
.rte { border: 1px solid var(--border-strong); border-radius: var(--r-sm); background: var(--bg); }
.rte:focus-within { border-color: var(--primary); box-shadow: 0 0 0 1px var(--primary); }
.rte-bar {
  position: sticky; top: 0; z-index: 1;
  display: flex; flex-wrap: wrap; gap: 4px; align-items: center;
  padding: 6px; border-bottom: 1px solid var(--border); background: var(--bg-light);
  border-radius: var(--r-sm) var(--r-sm) 0 0;
}
.rte-btn {
  min-width: 32px; height: 32px; padding: 0 8px;
  font: inherit; font-size: 14px; color: var(--text-2);
  border: 1px solid transparent; border-radius: var(--r-sm); background: none; cursor: pointer;
}
.rte-btn:hover { background: var(--bg); border-color: var(--border-strong); }
.rte-btn.on { background: var(--primary-soft); color: var(--primary); border-color: color-mix(in srgb, var(--primary) 35%, transparent); }
.rte-btn:disabled { opacity: .4; cursor: default; }
.rte-btn:focus-visible { outline: 2px solid var(--primary); outline-offset: 1px; }
.rte-sep { width: 1px; height: 20px; background: var(--border-strong); margin: 0 2px; }
.rte-panel { display: grid; gap: 8px; padding: 10px; border-bottom: 1px solid var(--border); background: var(--bg); }
.rte-field { display: grid; gap: 4px; font-size: 13px; color: var(--text-3); }
.rte-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.grow { flex: 1; }
.rte-body :deep(.rte-content) { padding: 12px; min-height: 180px; max-width: none; outline: none; }
.rte-body :deep(.rte-content a) { color: var(--primary); text-decoration: underline; }
.rte-body :deep(.ProseMirror-selectednode) { outline: 2px solid var(--primary); outline-offset: 2px; border-radius: var(--r-sm); }
.rte-body :deep(.md-button-wrapper a) { pointer-events: none; }
</style>
