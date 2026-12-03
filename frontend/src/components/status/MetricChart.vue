<script setup>
import { computed } from 'vue'
import { Bar, Line } from 'vue-chartjs'
import {
  BarController, BarElement, CategoryScale, Chart as ChartJS, Filler, LinearScale,
  LineController, LineElement, PointElement, TimeScale, Tooltip,
} from 'chart.js'
import 'chartjs-adapter-date-fns'
import { cs, enGB } from 'date-fns/locale'
import { useI18n } from '@/i18n'
import { formatValue } from '@/lib/status.js'

ChartJS.register(
  BarController, BarElement, LineController, LineElement, PointElement,
  CategoryScale, LinearScale, TimeScale, Tooltip, Filler,
)

const { t, locale } = useI18n()

const props = defineProps({
  series: { type: Object, required: true },
  height: { type: Number, default: 220 },
})

const points = computed(() =>
  (props.series.points || [])
    .filter((p) => !p.gap)
    .map((p) => ({ x: new Date(p.t).getTime(), y: p.v }))
    .filter((p) => Number.isFinite(p.x))
    .slice(-2000),
)

const hasData = computed(() => points.value.some((p) => p.y !== null && p.y !== undefined))

const yAxisMax = computed(() => {
  const values = points.value
    .map((point) => point.y)
    .filter((value) => Number.isFinite(value))
  if (!values.length) return undefined

  const max = Math.max(Math.max(...values) * 1.15, 0.1)
  return props.series.crit == null ? max : Math.min(max, props.series.crit)
})

function colorFor(value) {
  if (value === null || value === undefined) return 'var(--status-unknown)'
  const { warn, crit } = props.series
  if (crit != null && value >= crit) return '#d93a34'
  if (warn != null && value >= warn) return '#c9a227'
  return '#3f9c4a'
}

const chartData = computed(() => ({
  datasets: [
    {
      label: props.series.label,
      data: points.value,
      backgroundColor: points.value.map((p) => colorFor(p.y)),
      borderColor: props.series.sparse ? 'rgba(80,75,85,0.35)' : undefined,
      pointBackgroundColor: points.value.map((p) => colorFor(p.y)),
      pointRadius: props.series.sparse ? 4 : 0,
      borderWidth: props.series.sparse ? 1 : 0,
      spanGaps: false,
      borderRadius: 3,
      barPercentage: 0.9,
      categoryPercentage: 1,
    },
  ],
}))

const options = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  parsing: false,
  scales: {
    x: {
      type: 'time',
      adapters: { date: { locale: locale.value === 'en' ? enGB : cs } },
      time: {
        tooltipFormat: 'd. M. HH:mm:ss',
        displayFormats: {
          millisecond: 'HH:mm:ss', second: 'HH:mm:ss', minute: 'HH:mm',
          hour: 'HH:mm', day: 'd. M.', week: 'd. M.', month: 'LLL yyyy',
        },
      },
      ticks: {
        maxRotation: 0,
        autoSkip: true,
        maxTicksLimit: 8,
        color: '#6b6672',
        font: { size: 11 },
      },
      grid: { display: false },
    },
    y: {
      beginAtZero: true,
      max: yAxisMax.value ?? props.series.axisMax ?? undefined,
      ticks: {
        color: '#6b6672',
        font: { size: 11 },
        maxTicksLimit: 6,
        callback: (v) => formatValue(v, props.series.unit, locale.value),
      },
      grid: { color: 'rgba(80,75,85,0.10)' },
    },
  },
  plugins: {
    tooltip: {
      callbacks: {
        label: (ctx) => `${props.series.label}: ${formatValue(ctx.parsed.y, props.series.unit, locale.value)}`,
      },
    },
  },
}))
</script>

<template>
  <div class="wrap" :style="{ height: height + 'px' }">
    <p v-if="!hasData" class="none muted small">{{ t('status.panel.noData') }}</p>
    <Line v-else-if="series.sparse" :data="chartData" :options="options" />
    <Bar v-else :data="chartData" :options="options" />
  </div>
</template>

<style scoped>
.wrap { position: relative; }
.none { position: absolute; inset: 0; display: grid; place-items: center; }
</style>
