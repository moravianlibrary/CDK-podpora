<script setup>
import { computed } from 'vue'
import { useI18n } from '@/i18n'
import { statusColor, statusLabel } from '@/lib/status.js'

const props = defineProps({
  status: { type: String, default: 'UNKNOWN' },
})

const { t } = useI18n()
const color = computed(() => statusColor(props.status))
const text = computed(() => statusLabel(t, props.status))
</script>

<template>
  <span class="pill" :style="{ '--pill-color': color }">
    <span class="dot" aria-hidden="true"></span>{{ text }}
  </span>
</template>

<style scoped>
.pill {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 3px 10px 3px 8px;
  border-radius: var(--r-pill);
  border: 1px solid color-mix(in srgb, var(--pill-color) 40%, transparent);
  background: color-mix(in srgb, var(--pill-color) 12%, transparent);
  color: color-mix(in srgb, var(--pill-color) 75%, var(--ink-strong));
  font-size: 0.8125rem;
  font-weight: 500;
  white-space: nowrap;
}
.dot {
  width: 8px; height: 8px;
  border-radius: 50%;
  background: var(--pill-color);
  flex: 0 0 auto;
}
</style>
