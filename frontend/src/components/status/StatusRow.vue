<script setup>
import { computed, ref } from 'vue'
import LibraryLogo from './LibraryLogo.vue'
import { useI18n } from '@/i18n'
import { formatPercent, libraryStatusSentence, statusColor } from '@/lib/status.js'

const props = defineProps({
  id: { type: String, required: true },
  name: { type: String, required: true },
  subtitle: { type: String, default: '' },
  status: { type: String, default: 'UNKNOWN' },
  fault: { type: String, default: null },
  logoUrl: { type: String, default: null },
  logoText: { type: String, default: '' },
  uptime: { type: Object, default: null },
  url: { type: String, default: '' },
  to: { type: [String, Object], required: true },
})

const { t, locale } = useI18n()
const open = ref(false)
const color = computed(() => statusColor(props.status))
const sentence = computed(() => props.subtitle || libraryStatusSentence(t, props.status, props.fault))
const buckets = computed(() => (props.uptime?.buckets || []).slice(-48))
const uptimeLabel = computed(() => {
  const value = props.uptime?.uptimePct
  return value === null || value === undefined ? '—' : `${formatPercent(value, locale.value)} %`
})
</script>

<template>
  <div class="row" :class="{ open }" :style="{ '--c': color }">
    <button type="button" class="row-btn" :aria-expanded="open" @click="open = !open">
      <span class="bar" aria-hidden="true"></span>
      <LibraryLogo :id="id" :name="name" :logo-url="logoUrl" :logo-text="logoText" :size="36" />
      <span class="who">
        <b>{{ name }}</b>
        <small v-if="sentence">{{ sentence }}</small>
      </span>
      <span class="strip" role="img" :aria-label="`${t('status.uptime')}: ${uptimeLabel}`">
        <i v-for="bucket in buckets" :key="bucket.t" :style="{ background: bucket.samples ? statusColor(bucket.status) : 'transparent' }"></i>
      </span>
      <span class="pill"><span class="dot" :style="{ '--c': color }"></span>{{ t(`status.label.${status}`) }}</span>
      <span class="chev" aria-hidden="true">›</span>
    </button>
    <div v-if="open" class="more">
      <span class="muted">{{ t('status.uptime') }} <b>{{ uptimeLabel }}</b></span>
      <div class="related">
        <router-link class="rel" :to="to">{{ t('status.details') }}</router-link>
        <a v-if="url" class="rel" :href="url">{{ t('status.openCdk') }}</a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.row { border-top: 1px solid var(--border); }
.row:first-child { border-top: 0; }
.row-btn { display: grid; grid-template-columns: 4px 36px minmax(0, 1fr) minmax(120px, 220px) 118px 14px; align-items: center; gap: 14px; padding: 10px 14px 10px 0; width: 100%; border: 0; background: var(--bg); cursor: pointer; text-align: left; }
.row-btn:hover { background: var(--bg-light); }
.bar { align-self: stretch; background: var(--c); margin-block: -10px; }
.who { display: grid; min-width: 0; }
.who b { color: var(--text); font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.who small { color: var(--text-3); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.strip { display: flex; gap: 1px; height: 18px; background: var(--bg-light); border-radius: 3px; padding: 1px; }
.strip i { flex: 1 1 0; min-width: 0; border-radius: 1px; opacity: .85; }
.pill { justify-self: end; display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 500; padding: 3px 10px; border-radius: 999px; background: color-mix(in srgb, var(--c) 13%, var(--bg)); color: var(--text); white-space: nowrap; }
.chev { color: var(--text-dis); font-size: 18px; line-height: 1; transition: transform .15s; }
.row.open .chev { transform: rotate(90deg); }
.more { display: flex; flex-wrap: wrap; gap: 10px 24px; align-items: center; padding: 4px 16px 14px 68px; font-size: 14px; }
.more b { color: var(--text); font-weight: 500; font-variant-numeric: tabular-nums; }
@media (max-width: 720px) {
  .row-btn { grid-template-columns: 4px 36px minmax(0, 1fr) auto 14px; }
  .strip { display: none; }
  .more { padding-left: 18px; }
}
</style>
