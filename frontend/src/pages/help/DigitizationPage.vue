<script setup>
import MarkdownBlock from '@/components/ui/MarkdownBlock.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useMarkdownBlocks } from '@/composables/useMarkdownBlocks.js'

const { t } = useI18n()
usePageTitle(() => t('page.digi.title'))
const blocks = useMarkdownBlocks('suggest-digitization.md')
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('page.digi.title') }}</h1>
    <MarkdownBlock :block="blocks.obecny" class="digi" />
  </div>
</template>

<style scoped>
.digi :deep(img) { display: block; width: min(100%, 520px) !important; margin: 8px 0 !important; border: 1px solid var(--border) !important; border-radius: var(--r) !important; }
</style>
