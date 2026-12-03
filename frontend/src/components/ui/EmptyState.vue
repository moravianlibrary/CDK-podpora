<script setup>
import { useI18n } from '@/i18n'

const { t } = useI18n()
defineProps({
  title: { type: String, default: '' },
  detail: { type: String, default: '' },
})
</script>

<template>
  <div class="empty">
    <p class="title">{{ title || t('status.empty') }}</p>
    <p v-if="detail" class="muted small">{{ detail }}</p>
    <slot />
  </div>
</template>

<style scoped>
.empty {
  padding: var(--sp-8) var(--sp-4);
  text-align: center;
  color: var(--ink-soft);
}
.title { font-weight: 500; color: var(--ink); }
</style>
