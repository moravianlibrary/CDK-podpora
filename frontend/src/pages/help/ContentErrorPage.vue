<script setup>
import { useRoute } from 'vue-router'
import MarkdownBlock from '@/components/ui/MarkdownBlock.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useMarkdownBlocks } from '@/composables/useMarkdownBlocks.js'

const { t } = useI18n()
usePageTitle(() => t('page.obsahovaChyba.title'))
const blocks = useMarkdownBlocks('content-error.md')
const route = useRoute()
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('page.obsahovaChyba.title') }}</h1>
    <MarkdownBlock :block="blocks.obecny" />
    <div>
      <router-link class="btn" :to="{ path: '/formular/formular-pro-nahlaseni-obsahove-chyby', query: { from: route.fullPath } }">
        {{ t('page.obsahovaChyba.roletLabel') }}
      </router-link>
    </div>
  </div>
</template>
