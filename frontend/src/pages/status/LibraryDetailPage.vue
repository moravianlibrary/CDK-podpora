<script setup>
import { computed } from 'vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import MetricPanel from '@/components/status/MetricPanel.vue'
import MetricReadout from '@/components/status/MetricReadout.vue'
import StatusCard from '@/components/status/StatusCard.vue'
import UptimeStrip from '@/components/status/UptimeStrip.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { usePoll } from '@/composables/usePoll.js'
import config from '@/config.js'
import { extractUuid } from '@/api/cdk.js'
import { formatPercent, libraryStatusSentence } from '@/lib/status.js'

const props = defineProps({ libraryId: { type: String, required: true } })
const { t, locale } = useI18n()

const { data, error, loading } = usePoll(`/client/library/${props.libraryId}`, 15000)

const library = computed(() => data.value?.library ?? null)
usePageTitle(() => (library.value ? `${library.value.shortName || library.value.name} · ${t('nav.status')}` : t('nav.status')))

const series = computed(() => data.value?.series ?? {})
const probeSeries = computed(() => [series.value.metadata, series.value.image].filter(Boolean))
const renderSeries = computed(() => [series.value.render].filter(Boolean))
const notFound = computed(() => error.value?.status === 404)
const measuredDocUrl = computed(() => {
  const docUrl = library.value?.docUrl || ''
  if (docUrl.startsWith(`${config.cdkClientUrl}/`)) return docUrl
  const uuid = extractUuid(docUrl)
  return uuid ? `${config.cdkClientUrl}/view/${uuid}` : ''
})
const sentence = computed(() => library.value
  ? libraryStatusSentence(t, library.value.status, library.value.fault)
  : '')
const uptimePercent = computed(() => {
  const value = library.value?.uptime?.uptimePct
  return value === null || value === undefined ? '—' : `${formatPercent(value, locale.value)} %`
})
</script>

<template>
  <div class="col col--wide stack page">
    <EmptyState v-if="notFound" :title="t('status.lib.notFound')" :detail="t('status.lib.unknownId', { id: libraryId })">
      <router-link to="/stav" class="btn" style="margin-top: var(--sp-4)">{{ t('nav.status') }}</router-link>
    </EmptyState>
    <EmptyState v-else-if="loading && !data" :title="t('status.loadingShort')" />
    <EmptyState v-else-if="error && !data" :title="t('status.loadError')" />

    <template v-else-if="library">
      <router-link to="/stav" class="back">{{ t('status.back') }}</router-link>

      <StatusCard
        :id="library.id"
        size="lg"
        :title="library.name"
        :subtitle="library.shortName !== library.name ? library.shortName : ''"
        :status="library.status"
        :logo-url="library.logoUrl"
      >
        <p v-if="sentence" class="summary">{{ sentence }}</p>
        <UptimeStrip
          :buckets="library.uptime?.buckets || []"
          :bucket-ms="library.uptime?.bucketMs"
          :since="library.uptime?.since"
          :uptime-pct="library.uptime?.uptimePct"
          :show-percent="false"
        />
        <p class="muted tiny uptime-detail">{{ t('status.uptime') }}: <strong>{{ uptimePercent }}</strong></p>
        <div v-if="measuredDocUrl" class="links small">
          <a :href="measuredDocUrl">{{ t('status.lib.measuredDoc') }}</a>
        </div>
      </StatusCard>

      <details class="technical">
        <summary>{{ t('status.technical') }}</summary>
        <div class="technical-content">
          <div class="metrics">
            <MetricReadout :label="t('status.metric.metadata')" :metric="library.metrics?.metadata" technical />
            <MetricReadout :label="t('status.metric.image')" :metric="library.metrics?.image" technical />
            <MetricReadout :label="t('status.metric.render')" :metric="library.metrics?.render" technical />
            <MetricReadout :label="t('status.metric.index')" :metric="library.metrics?.index" technical />
          </div>
          <MetricPanel
            v-if="probeSeries.length"
            :title="t('status.panel.probes')"
            :caption="t('status.panel.probesCaption')"
            :series="probeSeries"
            :metrics="library.metrics"
          />

          <MetricPanel
            v-if="renderSeries.length"
            :title="t('status.panel.render')"
            :caption="t('status.panel.renderCaption')"
            :series="renderSeries"
            :metrics="library.metrics"
          />
        </div>
      </details>

    </template>
  </div>
</template>

<style scoped>
.page { gap: var(--sp-6); }
.back { align-self: flex-start; }
.summary { font-weight: 500; }
.uptime-detail strong { color: var(--ink); font-variant-numeric: tabular-nums; }
.technical { border-top: 1px solid var(--line); }
.technical summary { padding-block: var(--sp-3); font-weight: 600; cursor: pointer; color: var(--ink-strong); }
.technical-content { display: flex; flex-direction: column; gap: var(--sp-4); padding-top: var(--sp-2); }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: var(--sp-4); }
.links { display: flex; gap: var(--sp-4); flex-wrap: wrap; }
.links a { color: var(--brand-dark); }
</style>
