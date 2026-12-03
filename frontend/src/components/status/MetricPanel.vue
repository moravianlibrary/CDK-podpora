<script setup>
import { computed } from 'vue'
import MetricChart from './MetricChart.vue'
import { useI18n } from '@/i18n'
import { formatAgo, formatValue } from '@/lib/status.js'

const props = defineProps({
  title: { type: String, required: true },
  caption: { type: String, default: '' },
  series: { type: Array, default: () => [] },
  metrics: { type: Object, default: () => ({}) },
})

const { t, locale } = useI18n()
const DISPLAY_WINDOW_MS = 2 * 60 * 60 * 1000

const visibleSeries = computed(() => {
  const cutoff = Date.now() - DISPLAY_WINDOW_MS
  return props.series.map((item) => ({
    ...item,
    points: (item.points || []).filter((point) => {
      const timestamp = new Date(point.t).getTime()
      return Number.isFinite(timestamp) && timestamp >= cutoff
    }),
  }))
})

const staleNote = computed(() => {
  const sparse = props.series.find((s) => s.sparse)
  const metric = sparse ? props.metrics[sparse.key] : null
  if (!metric?.at) return ''
  const ago = metric.stale ? formatAgo(t, metric.ageSec) : ''
  return ago ? t('status.panel.lastMeasured', { ago }) : ''
})

function stats(series) {
  const values = (series.points || []).map((p) => p.v).filter((v) => v !== null && v !== undefined)
  if (!values.length) return null
  const avg = values.reduce((a, b) => a + b, 0) / values.length
  return {
    avg: formatValue(avg, series.unit, locale.value),
    max: formatValue(Math.max(...values), series.unit, locale.value),
    n: values.length,
  }
}
</script>

<template>
  <section class="card panel">
    <header>
      <h3 class="section-title">{{ title }}</h3>
      <p v-if="caption" class="muted small">{{ caption }}</p>
      <p class="muted tiny">{{ t('status.panel.window') }}</p>
      <p v-if="staleNote" class="muted tiny">{{ staleNote }}</p>
    </header>

    <div v-for="s in visibleSeries" :key="s.key" class="series">
      <div class="series-head">
        <span class="label">{{ s.label }}</span>
        <span v-if="stats(s)" class="muted tiny">
          {{ t('status.panel.stats', stats(s)) }}
        </span>
      </div>
      <MetricChart :series="s" :height="s.sparse ? 180 : 200" />
    </div>
  </section>
</template>

<style scoped>
.panel { padding: var(--sp-5); display: flex; flex-direction: column; gap: var(--sp-5); }
.series { display: flex; flex-direction: column; gap: var(--sp-2); }
.series-head { display: flex; justify-content: space-between; align-items: baseline; gap: var(--sp-3); flex-wrap: wrap; }
.label { font-weight: 500; }
</style>
