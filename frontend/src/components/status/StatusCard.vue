<script setup>
import { computed } from 'vue'
import LibraryLogo from './LibraryLogo.vue'
import StatusPill from './StatusPill.vue'
import { useI18n } from '@/i18n'
import { statusColor, statusIcon, statusLabel } from '@/lib/status.js'

const props = defineProps({
  size: { type: String, default: 'sm' },
  id: { type: String, required: true },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  status: { type: String, default: 'UNKNOWN' },
  logoUrl: { type: String, default: null },
  logoText: { type: String, default: '' },
  to: { type: [String, Object], default: null },
})

const { t } = useI18n()
const color = computed(() => statusColor(props.status))
const icon = computed(() => statusIcon(props.status))
const large = computed(() => props.size === 'lg')
</script>

<template>
  <component
    :is="to ? 'router-link' : 'div'"
    :to="to || undefined"
    class="card status-card"
    :class="[`status-card--${size}`, { 'status-card--link': to }]"
    :style="{ '--status-color': color }"
  >
    <div class="head">
      <LibraryLogo
        :id="id"
        :name="title"
        :logo-url="logoUrl"
        :logo-text="logoText"
        :size="large ? 56 : 40"
      />
      <div class="titles">
        <p class="title">{{ title }}</p>
        <p v-if="subtitle" class="subtitle muted tiny" :title="subtitle">{{ subtitle }}</p>
      </div>
      <img v-if="icon" class="icon" :src="icon" :alt="statusLabel(t, status)" />
    </div>

    <div class="pill-row"><StatusPill :status="status" /></div>

    <slot />

  </component>
</template>

<style scoped>
.status-card {
  --pad: var(--sp-4);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--pad);
  border-left: 6px solid var(--status-color);
  color: inherit;
}
.status-card--lg { --pad: var(--sp-6); }
.status-card--link { transition: box-shadow 0.15s ease, transform 0.1s ease; }
.status-card--link:hover {
  box-shadow: var(--shadow-2);
  transform: translateY(-2px);
  text-decoration: none;
}
.head { display: flex; align-items: center; gap: var(--sp-3); }
.pill-row { display: flex; }
.titles { flex: 1 1 auto; min-width: 0; }
.title {
  font-weight: 600;
  color: var(--ink-strong);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.status-card--lg .title { font-size: 1.125rem; }
.subtitle {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
}
.status-card--sm .titles { min-height: calc(1.5em + 2 * 0.8125rem * 1.5); }
.icon { width: 28px; height: 28px; flex: 0 0 auto; }
</style>
