<script setup>
import { computed, ref } from 'vue'
import AdminMessage from '@/components/status/AdminMessage.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusRow from '@/components/status/StatusRow.vue'
import config from '@/config.js'
import { CDK_LOGO_URL } from '@/data/libraries.js'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useServiceStatus } from '@/composables/useServiceStatus.js'
import { OK, severityRank, statusColor } from '@/lib/status.js'

const { t, locale } = useI18n()
usePageTitle(() => t('nav.status'))
const { data, error, loading, libraries, shell, troubled } = useServiceStatus()

const query = ref('')
const onlyProblems = ref(false)

const active = computed(() => libraries.value.filter((lib) => lib.monitoringActive !== false))
const overall = computed(() => {
  if (shell.value?.status === 'VYPADEK') return 'VYPADEK'
  if (troubled.value.some((lib) => lib.status === 'VYPADEK')) return 'VYPADEK'
  if (troubled.value.length || shell.value?.status === 'MOZNY_PROBLEM') return 'MOZNY_PROBLEM'
  return data.value?.overall?.status === 'UNKNOWN' && !libraries.value.length ? 'UNKNOWN' : OK
})

const headline = computed(() => {
  const count = active.value.length
  if (shell.value?.status === 'VYPADEK') return { title: t('status.title.down'), text: t('status.portalDown') }
  if (overall.value === 'UNKNOWN') return { title: t('status.title.unknown'), text: '' }
  if (!troubled.value.length && shell.value?.status === 'MOZNY_PROBLEM') return { title: t('status.title.warn'), text: t('status.portalWarn') }
  if (!troubled.value.length) return { title: t('status.title.ok'), text: t('status.allOk', { count }) }
  const anyDown = troubled.value.some((lib) => lib.status === 'VYPADEK')
  return {
    title: anyDown ? t('status.title.down') : t('status.title.warn'),
    text: t('status.some', { bad: troubled.value.length, count }),
  }
})

const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  return [...libraries.value]
    .filter((lib) => !onlyProblems.value || (lib.status !== OK && lib.status !== 'UNKNOWN'))
    .filter((lib) => !q || `${lib.name} ${lib.shortName || ''} ${lib.id}`.toLowerCase().includes(q))
    .sort((a, b) =>
      severityRank(a.status) - severityRank(b.status) ||
      (b.weight || 0) - (a.weight || 0) ||
      (a.name || '').localeCompare(b.name || '', 'cs'),
    )
})

const updated = computed(() =>
  data.value?.generatedAt
    ? new Date(data.value.generatedAt).toLocaleTimeString(locale.value === 'en' ? 'en-GB' : 'cs-CZ')
    : '',
)
</script>

<template>
  <div class="col col--wide">
    <router-link to="/" class="back">{{ t('common.backToHelp') }}</router-link>
    <EmptyState v-if="loading && !data" :title="t('status.loading')" />
    <EmptyState v-else-if="error && !data" :title="t('status.error')" />

    <template v-else-if="data">
      <AdminMessage :message="data.adminMessage" />

      <section class="overall" :style="{ '--c': statusColor(overall) }">
        <span class="big"><AppIcon :name="overall === OK ? 'check' : 'bang'" :size="24" /></span>
        <div>
          <h1 aria-live="polite">{{ headline.title }}</h1>
          <p v-if="headline.text">{{ headline.text }}</p>
        </div>
      </section>

      <div v-if="shell" class="rows">
        <StatusRow
          id="cdk"
          :logo-url="CDK_LOGO_URL"
          logo-text="ČDK"
          :name="t('status.portal')"
          :subtitle="t('status.portalSub')"
          :status="shell.status"
          :uptime="shell.uptime"
          :url="config.cdkClientUrl"
          to="/stav/portal"
        />
      </div>

      <div class="head">
        <div>
          <h2 class="section-title">{{ t('status.libraries') }}</h2>
          <p class="sub small">{{ t('status.librariesNote') }}</p>
        </div>
        <div class="tools">
          <input v-model="query" class="search" type="search" :placeholder="t('status.search')" :aria-label="t('status.search')" />
          <button
            v-if="troubled.length"
            type="button"
            class="chip"
            :aria-pressed="onlyProblems"
            @click="onlyProblems = !onlyProblems"
          >
            {{ t('status.onlyProblems', { count: troubled.length }) }}
          </button>
        </div>
      </div>

      <div class="rows">
        <StatusRow
          v-for="lib in shown"
          :key="lib.id"
          :id="lib.id"
          :name="lib.shortName || lib.name"
          :status="lib.status"
          :fault="lib.fault"
          :logo-url="lib.logoUrl"
          :uptime="lib.uptime"
          :to="`/stav/${lib.id}`"
        />
        <p v-if="!shown.length" class="sub empty">{{ t('status.noMatch') }}</p>
      </div>

      <p v-if="updated" class="sub tiny">{{ t('status.updated', { time: updated }) }}</p>
    </template>
  </div>
</template>

<style scoped>
.overall { display: flex; gap: 16px; align-items: center; padding: 18px 20px; border-radius: var(--r); background: color-mix(in srgb, var(--c) 9%, var(--bg)); }
.big { width: 44px; height: 44px; border-radius: 50%; background: var(--c); display: grid; place-items: center; color: #fff; flex: 0 0 auto; }
.overall h1 { font-size: 22px; font-weight: 600; }
.overall p { font-size: 15px; color: var(--text-2); }
.rows { display: grid; background: var(--bg); border: 1px solid var(--border); border-radius: var(--r); overflow: hidden; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.head p { max-width: 60ch; }
.tools { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.search { padding: 7px 12px; border-radius: var(--r); border: 1px solid var(--border-strong); background: var(--bg); color: var(--text); font: inherit; font-size: 14px; width: 220px; max-width: 100%; }
.chip { border: 1px solid var(--border-strong); background: var(--bg); border-radius: 999px; padding: 6px 12px; font-size: 13px; cursor: pointer; color: var(--text-2); }
.chip[aria-pressed="true"] { background: var(--primary); border-color: var(--primary); color: var(--on-primary); }
.empty { padding: 16px; }
</style>
