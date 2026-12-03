<script setup>
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'

const { t } = useI18n()
usePageTitle(() => t('notFound.title'))
</script>

<template>
  <div class="col">
    <h1 class="h-page">{{ t('notFound.title') }}</h1>
    <div><router-link to="/" class="btn">{{ t('notFound.back') }}</router-link></div>
  </div>
</template>
