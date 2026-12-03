<script setup>
import { computed, ref, watch } from 'vue'
import AvailabilityTag from '@/components/help/AvailabilityTag.vue'
import DocLinkBox from '@/components/help/DocLinkBox.vue'
import FoldItem from '@/components/ui/FoldItem.vue'
import LastResort from '@/components/help/LastResort.vue'
import MarkdownBlock from '@/components/ui/MarkdownBlock.vue'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useCdkUser } from '@/composables/useCdkUser.js'
import { useDocument } from '@/composables/useDocument.js'
import { useMarkdownBlocks } from '@/composables/useMarkdownBlocks.js'

const { t } = useI18n()
usePageTitle(() => t('page.pristup.title'))
const blocks = useMarkdownBlocks('document-access.md')
const { document } = useDocument()
const { user, loggedIn, dnntAccess } = useCdkUser()

const sections = [
  { id: 'public', block: 'text2', label: 'access.desc.public' },
  { id: 'dnnt', block: 'text1', label: 'access.desc.dnnt' },
  { id: 'library', block: 'text3', label: 'access.desc.library' },
]

const open = ref(new Set())
const toggle = (id) => {
  open.value = open.value.has(id) ? new Set() : new Set([id])
}

watch(() => document.value?.availability, (availability) => {
  if (availability) open.value = new Set([availability])
}, { immediate: true })

const loginNote = computed(() => {
  if (!loggedIn.value) return { c: 'var(--warn)', text: t('login.no') }
  if (dnntAccess.value) return { c: 'var(--ok)', text: t('login.access', { name: user.value.name }) }
  return { c: 'var(--warn)', text: t('login.noAccess', { name: user.value.name }) }
})
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('page.pristup.title') }}</h1>
    <MarkdownBlock :block="blocks.obecny" />
    <DocLinkBox :hint="t('doc.hint.pristup')" />

    <div class="folds">
      <FoldItem
        v-for="section in sections"
        :key="section.id"
        :id="section.id"
        :open="open.has(section.id)"
        :highlight="document?.availability === section.id ? t('doc.yours') : ''"
        @toggle="toggle"
      >
        <template #head>
          <AvailabilityTag :value="section.id" />
          <span class="t">{{ t(section.label) }}</span>
        </template>
        <div v-if="section.id === 'dnnt'" class="note" :style="{ '--c': loginNote.c }">{{ loginNote.text }}</div>
        <MarkdownBlock :block="blocks[section.block]" />
      </FoldItem>
    </div>

    <LastResort form="dokument-ma-mit-jinou-dostupnost" />
  </div>
</template>

<style scoped>
.folds { display: grid; background: var(--bg); border: 1px solid var(--border); border-radius: var(--r); box-shadow: var(--card-shadow); overflow: hidden; }
</style>
