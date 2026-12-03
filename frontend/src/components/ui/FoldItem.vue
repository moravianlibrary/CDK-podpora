<script setup>
import { nextTick, ref } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  id: { type: String, required: true },
  open: { type: Boolean, default: false },
  highlight: { type: String, default: '' },
})
const emit = defineEmits(['toggle'])
const root = ref(null)

const MARGIN = 16

async function onClick() {
  const opening = !props.open
  emit('toggle', props.id)
  if (!opening) return
  await nextTick()
  requestAnimationFrame(() => {
    const el = root.value
    if (!el) return
    const top = el.getBoundingClientRect().top
    if (top >= MARGIN && top <= window.innerHeight * 0.25) return
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    window.scrollTo({ top: window.scrollY + top - MARGIN, behavior: reduce ? 'auto' : 'smooth' })
  })
}
</script>

<template>
  <div ref="root" class="fold" :class="{ open, hint: highlight }">
    <button
      type="button"
      class="fold-h"
      :id="`fold-h-${id}`"
      :aria-expanded="open"
      :aria-controls="`fold-b-${id}`"
      @click="onClick"
    >
      <slot name="head" />
      <span v-if="highlight" class="yours">{{ highlight }}</span>
      <span class="chev"><AppIcon name="chevron" :size="16" /></span>
    </button>
    <div v-show="open" class="fold-b" :id="`fold-b-${id}`" role="region" :aria-labelledby="`fold-h-${id}`">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.fold { border-top: 1px solid var(--border); background: var(--bg); scroll-margin-top: 16px; }
.fold:first-child { border-top: 0; }
.fold-h { display: flex; align-items: center; gap: 12px; width: 100%; padding: 14px 16px; border: 0; background: var(--bg); cursor: pointer; text-align: left; }
.fold-h:hover { background: var(--bg-light); }
.fold-h :deep(.t) { flex: 1; min-width: 0; color: var(--text); font-weight: 500; }
.chev { color: var(--text-dis); display: inline-flex; transition: transform .15s; margin-left: auto; }
.fold.open .chev { transform: rotate(90deg); }
.fold.hint .fold-h { background: color-mix(in srgb, var(--primary) 6%, var(--bg)); }
.fold.open .fold-h { border-bottom: 1px solid var(--border); }
.fold-b { padding: 16px 16px 20px; display: grid; gap: 12px; background: var(--bg); }
.yours { font-size: 12px; color: var(--primary); font-weight: 600; white-space: nowrap; }
</style>
