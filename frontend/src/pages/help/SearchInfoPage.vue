<script setup>
import LastResort from '@/components/help/LastResort.vue'
import MarkdownBlock from '@/components/ui/MarkdownBlock.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useMarkdownBlocks } from '@/composables/useMarkdownBlocks.js'

const { t } = useI18n()
usePageTitle(() => t('page.hledamInfo.title'))
const blocks = useMarkdownBlocks('finding-information.md')
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('page.hledamInfo.title') }}</h1>
    <MarkdownBlock :block="blocks.obecny" />
    <LastResort :title="t('lastResort.search')" form="mam-problem-s-vyhledavanim-v-textu-dokumentu" />
  </div>
</template>
