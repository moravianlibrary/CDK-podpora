<script setup>
import { useI18n } from '@/i18n'

const { t } = useI18n()
defineProps({ message: { type: Object, default: null } })
</script>

<template>
  <div v-if="message?.message" class="notice" role="status">
    <strong>{{ t('status.notice') }}</strong>
    <p>{{ message.message }}</p>
  </div>
</template>

<style scoped>
.notice {
  padding: var(--sp-4);
  border-radius: var(--r-md);
  border: 1px solid color-mix(in srgb, var(--status-warn) 45%, transparent);
  background: color-mix(in srgb, var(--status-warn) 12%, transparent);
}
.notice strong { display: block; margin-bottom: var(--sp-1); }
</style>
