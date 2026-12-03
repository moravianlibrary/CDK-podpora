<script setup>
import { computed } from 'vue'
import AvailabilityTag from './AvailabilityTag.vue'
import { useI18n } from '@/i18n'
import { LIBRARIES, libraryName } from '@/data/libraries.js'
import { statusColor } from '@/lib/status.js'
import { useServiceStatus } from '@/composables/useServiceStatus.js'

const props = defineProps({ document: { type: Object, required: true } })
const { t, locale } = useI18n()
const { libraryStatus } = useServiceStatus()

const status = computed(() => libraryStatus(props.document.leader))
const name = computed(() =>
  LIBRARIES[props.document.leader]
    ? libraryName(props.document.leader, locale.value)
    : status.value?.name || libraryName(props.document.leader, locale.value),
)
const troubled = computed(() => status.value && status.value.status !== 'OK' && status.value.status !== 'UNKNOWN')
</script>

<template>
  <div class="doc">
    <span class="code">{{ document.leader.toUpperCase().slice(0, 5) }}</span>
    <span class="ttl" :title="document.title">{{ document.title || document.uuid }}</span>
    <span class="meta">
      <span>{{ t('doc.fromLibrary') }} <b>{{ name }}</b></span>
      <AvailabilityTag v-if="document.availability" :value="document.availability" />
      <span v-if="troubled" class="st">
        <span class="dot" :style="{ '--c': statusColor(status.status) }"></span>
        {{ t(`status.label.${status.status}`) }}
      </span>
    </span>
  </div>
</template>

<style scoped>
.doc { display: grid; grid-template-columns: 40px minmax(0, 1fr); gap: 2px 12px; padding: 10px 12px; border-radius: var(--r); background: var(--bg-light); }
.code { grid-row: span 2; width: 40px; height: 40px; border-radius: var(--r); display: grid; place-items: center; font-weight: 600; font-size: 11px; color: var(--text); background: var(--bg); }
.ttl { color: var(--text); font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: center; font-size: 14px; color: var(--text-2); }
.meta b { font-weight: 500; color: var(--text); }
.st { display: inline-flex; align-items: center; gap: 6px; }
</style>
