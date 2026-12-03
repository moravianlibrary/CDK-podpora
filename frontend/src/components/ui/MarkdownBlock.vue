<script setup>
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { useRouterLinkInterceptor } from '@/composables/useRouterLinkInterceptor.js'
import { editor, openPanel } from '@/content/store.js'
import { useI18n } from '@/i18n'

const props = defineProps({
  html: { type: String, default: '' },
  block: { type: Object, default: null },
})

const { t } = useI18n()
const root = ref(null)
useRouterLinkInterceptor(root)

const content = computed(() => props.block?.html ?? props.html)
const editable = computed(() => Boolean(props.block) && editor.active && !editor.preview)
const selected = computed(() =>
  editor.panel?.type === 'block' && editor.panel.file === props.block?.file && editor.panel.label === props.block?.label,
)
const edit = () => openPanel({ type: 'block', file: props.block.file, label: props.block.label })
</script>

<template>
  <div class="md-block" :class="{ editable, selected }">
    <div ref="root" class="md" v-html="content"></div>
    <button v-if="editable" type="button" class="edit-chip" @click="edit">
      <AppIcon name="edit" :size="14" />{{ t('edit.block.edit') }}
    </button>
  </div>
</template>

<style scoped>
.md-block { position: relative; }
.md-block.editable {
  outline: 2px dashed color-mix(in srgb, var(--primary) 45%, transparent);
  outline-offset: 6px;
  border-radius: 2px;
  min-height: 28px;
  margin-top: 14px;
}
.md-block.selected { outline-style: solid; outline-color: var(--primary); }
.edit-chip {
  position: absolute; top: -30px; right: -6px;
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 8px; font: inherit; font-size: 12.5px; font-weight: 500;
  border-radius: 999px; border: 1px solid var(--primary);
  background: var(--primary); color: var(--on-primary); cursor: pointer;
}
.edit-chip:focus-visible { outline: 2px solid var(--text); outline-offset: 2px; }
</style>
