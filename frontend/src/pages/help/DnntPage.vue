<script setup>
import { computed, ref } from 'vue'
import FoldItem from '@/components/ui/FoldItem.vue'
import MarkdownBlock from '@/components/ui/MarkdownBlock.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useCdkUser } from '@/composables/useCdkUser.js'
import { useMarkdownBlocks } from '@/composables/useMarkdownBlocks.js'

const { t } = useI18n()
usePageTitle(() => t('page.dnnt.title'))
const blocks = useMarkdownBlocks('dnnt.md')
const { user, loggedIn, dnntAccess } = useCdkUser()

const labels = [
  { id: 'n', code: 'N' },
  { id: 'ao', code: 'A · Online' },
  { id: 'at', code: 'A · Terminál' },
  { id: 'pa', code: 'PA' },
  { id: 'none', code: '—' },
]

const open = ref(new Set())
const toggle = (id) => {
  open.value = open.value.has(id) ? new Set() : new Set([id])
}

const loginNote = computed(() => {
  if (!loggedIn.value) return { c: 'var(--warn)', text: t('login.no') }
  if (dnntAccess.value) return { c: 'var(--ok)', text: t('login.access', { name: user.value.name }) }
  return { c: 'var(--warn)', text: t('login.noAccess', { name: user.value.name }) }
})
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('page.dnnt.title') }}</h1>
    <MarkdownBlock :block="blocks.obecny" />
    <div class="folds">
      <FoldItem v-for="label in labels" :key="label.id" :id="`sdnnt-${label.id}`" :open="open.has(label.id)" @toggle="toggle(label.id)">
        <template #head>
          <span class="lic lic--plain">{{ label.code }}</span>
          <span class="t">{{ t(`sdnnt.${label.id}`) }}</span>
        </template>
        <div v-if="label.id === 'ao'" class="note" :style="{ '--c': loginNote.c }">{{ loginNote.text }}</div>
        <MarkdownBlock :block="blocks[label.id]" class="shot" />
      </FoldItem>
    </div>
  </div>
</template>

<style scoped>
.folds { display: grid; background: var(--bg); border: 1px solid var(--border); border-radius: var(--r); box-shadow: var(--card-shadow); overflow: hidden; }
.shot :deep(img) { display: block; width: 100%; max-width: 640px; border: 1px solid var(--border); border-radius: var(--r); }
</style>
