<script setup>
import { computed } from 'vue'
import { useI18n } from '@/i18n'

const props = defineProps({ value: { type: String, required: true } })
const { t } = useI18n()

const label = computed(() => ({
  public: t('page.pristup.rolet.public'),
  dnnt: t('page.pristup.rolet.dnnt'),
  library: t('page.pristup.rolet.library'),
})[props.value] || props.value)
</script>

<template>
  <span class="lic" :class="`lic--${value}`">{{ label }}</span>
</template>
