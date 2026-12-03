<script setup>
import { computed } from 'vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import MetricPanel from '@/components/status/MetricPanel.vue'
import MetricReadout from '@/components/status/MetricReadout.vue'
import StatusCard from '@/components/status/StatusCard.vue'
import UptimeStrip from '@/components/status/UptimeStrip.vue'
import config from '@/config.js'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { usePoll } from '@/composables/usePoll.js'
import { formatPercent, formatValue } from '@/lib/status.js'
import { CDK_LOGO_URL } from '@/data/libraries.js'

const { t, locale } = useI18n()
usePageTitle(() => `${t('status.portal')} · ${t('nav.status')}`)
const { data, error, loading } = usePoll('/client/shell', 15000)
const shell = computed(() => data.value?.shell ?? null)
const series = computed(() => Object.values(data.value?.series ?? {}).filter(Boolean))
const uptimePercent = computed(() => {
  const value = shell.value?.uptime?.uptimePct
  return value === null || value === undefined ? '—' : `${formatPercent(value, locale.value)} %`
})
</script>

<template>
  <div class="col col--wide stack page">
    <EmptyState v-if="loading && !data" :title="t('status.loadingShort')" />
    <EmptyState v-else-if="error && !data" :title="t('status.loadError')" />

    <template v-else-if="shell">
      <router-link to="/stav" class="back">{{ t('status.back') }}</router-link>

      <StatusCard id="cdk" size="lg" :logo-url="CDK_LOGO_URL" logo-text="ČDK" :title="shell.name" :status="shell.status">
        <p class="muted small">
          {{ t('status.shell.about') }}
        </p>
        <UptimeStrip
          :buckets="shell.uptime?.buckets || []"
          :bucket-ms="shell.uptime?.bucketMs"
          :since="shell.uptime?.since"
          :uptime-pct="shell.uptime?.uptimePct"
          :show-percent="false"
        />
        <p class="muted tiny uptime-detail">{{ t('status.uptime') }}: <strong>{{ uptimePercent }}</strong></p>
        <div class="metrics">
          <MetricReadout :label="t('status.metric.home')" :metric="shell.metrics?.home" />
          <MetricReadout :label="t('status.metric.search')" :metric="shell.metrics?.search" />
        </div>
        <a :href="config.cdkClientUrl" class="small link">{{ t('status.shell.open') }}</a>
      </StatusCard>

      <details class="technical">
        <summary>{{ t('status.technical') }}</summary>
        <div class="technical-content">
          <div class="metrics">
            <MetricReadout :label="t('status.metric.searchApi')" :metric="shell.metrics?.searchApi" technical />
            <MetricReadout :label="t('status.metric.homeHttp')" :metric="shell.metrics?.homeHttp" technical />
            <div v-if="shell.searchResults != null" class="readout">
              <span class="muted tiny">{{ t('status.metric.index') }}</span>
              <span class="value">{{ formatValue(shell.searchResults, 'records', locale) }}</span>
            </div>
          </div>
          <p v-if="shell.searchTerm" class="muted small">{{ t('status.shell.lastSearch', { term: shell.searchTerm }) }}</p>
          <MetricPanel
            v-if="series.length"
            :title="t('status.panel.portal')"
            :series="series"
            :metrics="shell.metrics"
          />
        </div>
      </details>
    </template>
  </div>
</template>

<style scoped>
.page { gap: var(--sp-6); }
.back { align-self: flex-start; }
.uptime-detail strong { color: var(--ink); font-variant-numeric: tabular-nums; }
.technical { border-top: 1px solid var(--line); }
.technical summary { padding-block: var(--sp-3); font-weight: 600; cursor: pointer; color: var(--ink-strong); }
.technical-content { display: flex; flex-direction: column; gap: var(--sp-4); padding-top: var(--sp-2); }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: var(--sp-4); }
.readout { display: flex; flex-direction: column; gap: 1px; }
.value { font-weight: 600; font-variant-numeric: tabular-nums; }
.link { color: var(--brand-dark); }
</style>
