<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch, watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import AppIcon from '@/components/ui/AppIcon.vue'
import PublishDialog from './PublishDialog.vue'
import StringsEditor from './StringsEditor.vue'
import TopicsEditor from './TopicsEditor.vue'

const BlockEditor = defineAsyncComponent(() => import('./BlockEditor.vue'))
import { useI18n } from '@/i18n'
import { useCdkUser } from '@/composables/useCdkUser.js'
import {
  closePanel, discardDraft, draftChanges, editor, openPanel, startEditing, stopEditing, wasEditing,
} from '@/content/store.js'

const { t } = useI18n()
const route = useRoute()
const { isAdmin, userLoaded } = useCdkUser()

const editableRoute = computed(() => !route.path.startsWith('/stav') && !route.path.startsWith('/admin'))
const onHome = computed(() => route.path === '/')
const count = computed(() => draftChanges.value.length)
const drawer = computed(() => editor.active && editor.panel && editor.panel.type !== 'publish')
const toast = ref('')
let toastTimer = null

watch([editableRoute, isAdmin, userLoaded], ([editable, admin, loaded]) => {
  if (!loaded) return
  if (!editable || !admin) stopEditing({ remember: admin })
  else if (!editor.active && wasEditing()) startEditing()
}, { immediate: true })
watch(() => route.path, () => { if (editor.panel?.type !== 'publish') closePanel() })

watchEffect(() => {
  document.body.classList.toggle('editing', editor.active)
  document.body.classList.toggle('editing-drawer', Boolean(drawer.value))
})

function togglePreview() {
  editor.preview = !editor.preview
  if (editor.preview) closePanel()
}

function discard() {
  if (window.confirm(t('edit.bar.discardConfirm'))) discardDraft()
}

function onPublished() {
  editor.preview = false
  toast.value = t('edit.publish.done')
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toast.value = '' }, 4000)
}

const panelTitle = computed(() => {
  switch (editor.panel?.type) {
    case 'block': return t('edit.block.title')
    case 'strings': return t('edit.strings.title')
    case 'topics': return t('edit.topics.title')
    default: return ''
  }
})

function onKey(event) {
  if (event.key === 'Escape' && drawer.value) closePanel()
}
onMounted(() => document.addEventListener('keydown', onKey))
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  document.body.classList.remove('editing', 'editing-drawer')
})
</script>

<template>
  <template v-if="isAdmin && editableRoute">
    <button
      v-if="!editor.active"
      type="button"
      class="fab"
      :aria-label="t('edit.start')"
      :title="t('edit.start')"
      @click="startEditing"
    >
      <AppIcon name="edit" :size="22" />
      <span v-if="count" class="fab-badge">{{ count }}</span>
    </button>

    <template v-else>
      <aside v-if="drawer" class="drawer" :aria-label="panelTitle">
        <header class="drawer-head">
          <h2>{{ panelTitle }}</h2>
          <button type="button" class="btn btn--sm btn--ghost" @click="closePanel">{{ t('edit.done') }}</button>
        </header>
        <div class="drawer-body">
          <BlockEditor v-if="editor.panel.type === 'block'" :key="`${editor.panel.file}#${editor.panel.label}`" :file="editor.panel.file" :label="editor.panel.label" />
          <StringsEditor v-else-if="editor.panel.type === 'strings'" :key="route.path" />
          <TopicsEditor v-else-if="editor.panel.type === 'topics'" />
        </div>
      </aside>

      <div class="bar" role="region" :aria-label="t('edit.bar.title')">
        <div class="bar-info">
          <b><AppIcon name="edit" :size="16" /> {{ editor.preview ? t('edit.bar.preview') : t('edit.bar.title') }}</b>
          <span class="sub tiny">{{ count ? t('edit.bar.changes', { count }) : t('edit.bar.noChanges') }} · {{ t('edit.bar.hint') }}</span>
        </div>
        <div class="bar-actions">
          <template v-if="!editor.preview">
            <button type="button" class="btn btn--sm btn--ghost" @click="openPanel({ type: 'strings' })">{{ t('edit.bar.strings') }}</button>
            <button v-if="onHome" type="button" class="btn btn--sm btn--ghost" @click="openPanel({ type: 'topics' })">{{ t('edit.bar.topics') }}</button>
          </template>
          <button type="button" class="btn btn--sm btn--ghost" :aria-pressed="editor.preview" @click="togglePreview">
            {{ editor.preview ? t('edit.bar.backToEdit') : t('edit.bar.preview') }}
          </button>
          <button v-if="count" type="button" class="btn btn--sm btn--ghost" @click="discard">{{ t('edit.bar.discard') }}</button>
          <button type="button" class="btn btn--sm" :disabled="!count" @click="openPanel({ type: 'publish' })">{{ t('edit.bar.publish') }}</button>
          <button type="button" class="btn btn--sm btn--ghost" :aria-label="t('edit.bar.exit')" :title="t('edit.bar.exit')" @click="stopEditing()">✕</button>
        </div>
      </div>

      <PublishDialog v-if="editor.panel?.type === 'publish'" @published="onPublished" />
    </template>
  </template>

  <div v-if="toast" class="toast" role="status">{{ toast }}</div>
</template>

<style scoped>
.fab {
  position: fixed; right: 20px; bottom: 20px; z-index: 150;
  width: 52px; height: 52px; border-radius: 50%;
  display: grid; place-items: center;
  border: 0; background: var(--primary); color: var(--on-primary);
  box-shadow: var(--shadow); cursor: pointer;
}
.fab:hover { background: var(--primary-hover); }
.fab:focus-visible { outline: 3px solid var(--text); outline-offset: 2px; }
.fab-badge {
  position: absolute; top: -4px; right: -4px; min-width: 20px; height: 20px; padding: 0 5px;
  border-radius: 999px; background: var(--warn); color: #000; font-size: 12px; font-weight: 600;
  display: grid; place-items: center;
}

.bar {
  position: fixed; left: 0; right: 0; bottom: 0; z-index: 200;
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  padding: 10px 20px; background: var(--bg); border-top: 2px solid var(--primary); box-shadow: var(--shadow);
}
.bar-info { display: grid; gap: 2px; min-width: 0; }
.bar-info b { display: inline-flex; align-items: center; gap: 6px; color: var(--primary); }
.bar-actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.btn:disabled { opacity: .5; cursor: default; }

.drawer {
  position: fixed; top: 0; right: 0; bottom: 64px; z-index: 190;
  width: min(420px, 100vw); display: flex; flex-direction: column;
  background: var(--bg); border-left: 1px solid var(--border); box-shadow: var(--shadow);
}
.drawer-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 14px 16px; border-bottom: 1px solid var(--border); }
.drawer-head h2 { font-size: 17px; font-weight: 600; }
.drawer-body { flex: 1; overflow: auto; padding: 14px 16px 24px; }

.toast {
  position: fixed; left: 50%; bottom: 84px; transform: translateX(-50%); z-index: 220;
  padding: 10px 16px; border-radius: var(--r); background: var(--text); color: var(--bg); font-size: 14.5px;
  box-shadow: var(--shadow);
}

@media (max-width: 640px) {
  .bar { padding: 8px 12px; }
  .bar-info .sub { display: none; }
  .drawer { bottom: 0; z-index: 205; }
}
</style>
