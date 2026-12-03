<script setup>
import { computed } from 'vue'
import { useI18n } from '@/i18n'
import { useServiceStatus } from '@/composables/useServiceStatus.js'

const { t } = useI18n()
const { data, shell, troubled } = useServiceStatus()

const line = computed(() => {
  if (!data.value) return null
  if (shell.value && shell.value.status === 'VYPADEK') return { c: 'var(--down)', bad: true, text: t('statusline.portal') }
  const down = troubled.value.filter((lib) => lib.status === 'VYPADEK')
  const slow = troubled.value.filter((lib) => lib.status !== 'VYPADEK')
  const names = (list) => list.map((lib) => lib.shortName || lib.name).join(', ')
  if (down.length) return { c: 'var(--down)', bad: true, text: t('statusline.down', { names: names(down) }) }
  if (slow.length) return { c: 'var(--warn)', bad: false, text: t('statusline.warn', { names: names(slow) }) }
  return { c: 'var(--ok)', bad: false, text: t('statusline.ok') }
})
</script>

<template>
  <router-link v-if="line" to="/stav" class="statusline" :class="{ bad: line.bad }">
    <span class="dot" :style="{ '--c': line.c }"></span>
    <span class="text">{{ line.text }}</span>
    <span class="go">{{ t('statusline.link') }}</span>
  </router-link>
</template>

<style scoped>
.statusline { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-radius: var(--r); background: var(--bg); border: 1px solid var(--border); font-size: 14px; color: var(--text-2); text-decoration: none; }
.statusline:hover { border-color: var(--border-strong); }
.statusline.bad { background: color-mix(in srgb, var(--down) 10%, var(--bg)); }
.text { flex: 1; min-width: 0; }
.go { color: var(--primary); font-weight: 500; white-space: nowrap; }
</style>
