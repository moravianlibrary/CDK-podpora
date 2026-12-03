<script setup>
import { computed } from 'vue'
import { useI18n } from '@/i18n'
import { errorLabel, formatAgo, formatValue, statusColor } from '@/lib/status.js'

const props = defineProps({
  label: { type: String, required: true },
  metric: { type: Object, default: null },
  technical: { type: Boolean, default: false },
})

const { t, locale } = useI18n()
const color = computed(() => (props.metric ? statusColor(props.metric.status) : 'var(--status-unknown)'))
const value = computed(() =>
  props.metric ? formatValue(props.metric.value, props.metric.unit, locale.value) : '—',
)
const error = computed(() => (props.technical ? errorLabel(t, props.metric?.error) : ''))
</script>

<template>
  <div class="readout">
    <span class="muted tiny">{{ label }}</span>
    <span class="value" :style="{ color }">{{ value }}</span>
    <span v-if="metric?.stale" class="muted tiny">{{ formatAgo(t, metric.ageSec) }}</span>
    <span v-else-if="error" class="muted tiny err">{{ error }}</span>
  </div>
</template>

<style scoped>
.readout { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.value { font-weight: 600; font-variant-numeric: tabular-nums; }
.err { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
