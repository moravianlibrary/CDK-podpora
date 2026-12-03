<script setup>
import { computed } from 'vue'
import DocLinkBox from '@/components/help/DocLinkBox.vue'
import LastResort from '@/components/help/LastResort.vue'
import MarkdownBlock from '@/components/ui/MarkdownBlock.vue'
import config from '@/config.js'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useDocument } from '@/composables/useDocument.js'
import { useMarkdownBlocks } from '@/composables/useMarkdownBlocks.js'
import { useServiceStatus } from '@/composables/useServiceStatus.js'
import { LIBRARIES, libraryName } from '@/data/libraries.js'

const { t, locale } = useI18n()
usePageTitle(() => t('page.technickaChyba.title'))
const blocks = useMarkdownBlocks('technical-error.md')
const { document } = useDocument()
const { data, error, shell, troubled, libraryStatus } = useServiceStatus()

const nameOf = (lib) => lib.shortName || lib.name

const check = computed(() => {
  if (!data.value) return error.value ? { c: 'var(--unknown)', text: t('tech.unknown') } : null
  if (shell.value && shell.value.status === 'VYPADEK') return { c: 'var(--down)', text: t('tech.portalDown') }
  if (troubled.value.length) {
    const down = troubled.value.some((lib) => lib.status === 'VYPADEK')
    return { c: down ? 'var(--down)' : 'var(--warn)', text: t('tech.someDown', { names: troubled.value.map(nameOf).join(', ') }) }
  }
  return { c: 'var(--ok)', text: t('tech.allOk') }
})

const allOk = computed(() => Boolean(data.value) && shell.value?.status !== 'VYPADEK' && !troubled.value.length)

const docProblem = computed(() => {
  if (!document.value) return ''
  const lib = libraryStatus(document.value.leader)
  if (!lib || lib.status === 'OK' || lib.status === 'UNKNOWN') return ''
  const name = LIBRARIES[document.value.leader] ? libraryName(document.value.leader, locale.value) : lib.name
  return t('tech.docDown', { name })
})
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('page.technickaChyba.title') }}</h1>
    <MarkdownBlock :block="blocks.obecny" />
    <h2 class="section-title">{{ t('tech.check') }}</h2>
    <div v-if="check" class="note" :style="{ '--c': check.c }" role="status">{{ check.text }}</div>
    <DocLinkBox :hint="t('doc.hint.technicka')" />
    <div v-if="docProblem" class="note" style="--c: var(--down)" role="status">{{ docProblem }}</div>
    <div class="related">
      <router-link class="rel" to="/stav">{{ t('tech.allLibraries') }}</router-link>
    </div>
    <LastResort :title="allOk ? t('tech.lastResortTitle') : t('tech.lastResortOther')">
      {{ t('tech.lastResortBody') }}
      <template #action>
        <a class="mail" :href="`mailto:${config.supportEmail}`">{{ config.supportEmail }}</a>
      </template>
    </LastResort>
  </div>
</template>
