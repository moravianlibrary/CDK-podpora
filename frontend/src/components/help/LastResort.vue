<script setup>
import { useRoute } from 'vue-router'
import { useI18n } from '@/i18n'

defineProps({
  title: { type: String, default: '' },
  form: { type: String, default: '' },
})
const { t } = useI18n()
const route = useRoute()
</script>

<template>
  <div class="lastresort">
    <p><b>{{ title || t('lastResort.title') }}</b> <slot>{{ t('lastResort.body') }}</slot></p>
    <router-link v-if="form" class="btn btn--ghost" :to="{ path: `/formular/${form}`, query: { from: route.fullPath } }">
      {{ t('lastResort.button') }}
    </router-link>
    <slot name="action" />
  </div>
</template>

<style scoped>
.lastresort { display: flex; align-items: center; gap: 12px 16px; flex-wrap: wrap; justify-content: space-between; padding: 16px 18px; border-radius: var(--r); background: var(--bg); border: 1px solid var(--border); margin-top: 8px; }
.lastresort p { font-size: 15px; color: var(--text-2); flex: 1 1 260px; }
.lastresort b { color: var(--text); font-weight: 600; }
</style>
