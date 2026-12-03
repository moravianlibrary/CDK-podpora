<script setup>
import { computed } from 'vue'
import { useI18n } from '@/i18n'
import { formatPercent, formatValue, numberLocale, statusColor, statusLabel } from '@/lib/status.js'

const props = defineProps({
  buckets: { type: Array, default: () => [] },
  bucketMs: { type: Number, default: 1800000 },
  unit: { type: String, default: 's' },
  count: { type: Number, default: 48 },
  since: { type: String, default: null },
  uptimePct: { type: Number, default: null },
  windowMs: { type: Number, default: 86400000 },
  showPercent: { type: Boolean, default: true },
})

const { t, locale } = useI18n()
const shown = computed(() => props.buckets.slice(-props.count))
const hasSamples = computed(() => shown.value.some((bucket) => bucket.samples > 0))
const sinceLabel = computed(() => {
  if (!props.since) return ''
  const timestamp = new Date(props.since).getTime()
  if (!Number.isFinite(timestamp) || timestamp <= Date.now() - props.windowMs) return ''
  return new Date(timestamp).toLocaleTimeString(numberLocale(locale.value), { hour: 'numeric', minute: '2-digit' })
})
const periodLabel = computed(() => {
  if (!hasSamples.value) return t('status.strip.noHistory')
  return sinceLabel.value ? t('status.strip.since', { time: sinceLabel.value }) : t('status.strip.last24')
})
const uptimeLabel = computed(() =>
  props.uptimePct === null || props.uptimePct === undefined
    ? ''
    : t('status.strip.percent', { value: formatPercent(props.uptimePct, locale.value) }),
)

function tooltip(bucket) {
  const from = new Date(bucket.t)
  const to = new Date(bucket.t + props.bucketMs)
  const fmt = (d) => d.toLocaleTimeString(numberLocale(locale.value), { hour: '2-digit', minute: '2-digit' })
  const range = `${fmt(from)}–${fmt(to)}`
  if (!bucket.samples) return t('status.strip.noData', { range })
  const avg = bucket.value === null ? '' : ` · Ø ${formatValue(bucket.value, props.unit, locale.value)}`
  return `${statusLabel(t, bucket.status)}${avg} · ${t('status.strip.samples', { n: bucket.samples })} · ${range}`
}
</script>

<template>
  <div class="uptime">
    <div v-if="shown.length" class="strip" role="img" :aria-label="t('status.strip.label')">
      <span
        v-for="bucket in shown"
        :key="bucket.t"
        class="pill"
        :style="{ background: bucket.samples ? statusColor(bucket.status) : 'transparent' }"
        :title="bucket.samples ? tooltip(bucket) : ''"
      ></span>
    </div>
    <div class="caption muted tiny">
      <span>{{ periodLabel }}</span>
      <span v-if="showPercent && uptimeLabel" class="uptime-percent">{{ uptimeLabel }}</span>
    </div>
  </div>
</template>

<style scoped>
.uptime { min-width: 0; }
.strip {
  display: flex;
  gap: 2px;
  align-items: stretch;
  height: 20px;
  padding: 2px;
  border-radius: var(--r-sm);
  background: var(--track);
}
.pill {
  flex: 1 1 0;
  min-width: 0;
  border-radius: 2px;
  opacity: 0.9;
  transition: opacity 0.1s ease;
}
.pill:hover { opacity: 1; }
.caption { display: flex; justify-content: space-between; gap: var(--sp-2); margin-top: var(--sp-1); }
.uptime-percent { color: var(--ink); font-variant-numeric: tabular-nums; }
</style>
