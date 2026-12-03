<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AvailabilityTag from '@/components/help/AvailabilityTag.vue'
import DocLinkBox from '@/components/help/DocLinkBox.vue'
import LastResort from '@/components/help/LastResort.vue'
import config from '@/config.js'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useDocument } from '@/composables/useDocument.js'
import { useServiceStatus } from '@/composables/useServiceStatus.js'
import { LIBRARIES, libraryContact, libraryName } from '@/data/libraries.js'

const NK_REPRO_SERVICE_URL = 'https://www.nkp.cz/sluzby/reprograficke-sluzby-kopie-na-objednavku'
const INTERLIBRARY_LOAN_URL = 'https://www.mzk.cz/sluzby/pro-verejnost/meziknihovni-vypujcky'

const { t, locale } = useI18n()
usePageTitle(() => t('docUsage.title'))
const { document } = useDocument()
const { libraryStatus } = useServiceStatus()

const route = useRoute()
const router = useRouter()

const QUERY = {
  availability: ['a', ['public', 'dnnt', 'library']],
  useType: ['u', ['private', 'public']],
  scope: ['s', ['part', 'whole']],
  commercial: ['c', ['commercial', 'noncommercial']],
}
const fromQuery = () => {
  const out = {}
  for (const [key, [param, allowed]] of Object.entries(QUERY)) {
    out[key] = allowed.includes(route.query[param]) ? route.query[param] : ''
  }
  return out
}

const sel = reactive({ ...fromQuery(), fromLink: false })

watch(() => [sel.availability, sel.useType, sel.scope, sel.commercial], () => {
  const query = { ...route.query }
  for (const [key, [param]] of Object.entries(QUERY)) {
    if (sel[key]) query[param] = sel[key]
    else delete query[param]
  }
  router.replace({ query })
})

watch(() => document.value?.availability, (availability) => {
  if (!availability) return
  if (sel.availability === availability) {
    sel.fromLink = true
    return
  }
  if (!sel.availability || sel.fromLink) {
    Object.assign(sel, { availability, useType: '', scope: '', commercial: '', fromLink: true })
  }
}, { immediate: true })

const step = computed(() => {
  if (!sel.availability) return 'availability'
  if (sel.availability === 'public') {
    if (!sel.useType) return 'public-use-question'
    return sel.useType === 'private' ? 'public-private-result' : 'public-public-result'
  }
  if (!sel.useType) return 'restricted-use-question'
  if (sel.useType === 'private') {
    if (!sel.scope) return 'restricted-scope-question'
    return sel.scope === 'part' ? 'restricted-part-result' : 'restricted-whole-result'
  }
  if (!sel.commercial) return 'restricted-commercial-question'
  return sel.commercial === 'noncommercial' ? 'restricted-noncommercial-result' : 'restricted-commercial-result'
})

const isResult = computed(() => step.value.endsWith('-result'))

const tree = ref(null)
const focusStep = () => nextTick(() => {
  const heading = tree.value?.querySelector('h2')
  if (!heading) return
  heading.setAttribute('tabindex', '-1')
  heading.focus({ preventScroll: true })
})

const choose = (key, value) => {
  const order = ['availability', 'useType', 'scope', 'commercial']
  const index = order.indexOf(key)
  order.slice(index + 1).forEach((k) => { sel[k] = '' })
  sel[key] = value
  if (key === 'availability') sel.fromLink = false
  focusStep()
}

const goBack = () => {
  const order = ['commercial', 'scope', 'useType', 'availability']
  const last = order.find((key) => sel[key])
  if (last) sel[last] = ''
  if (last === 'availability') sel.fromLink = false
  focusStep()
}

const leader = computed(() => document.value?.leader || '')
const leaderName = computed(() => {
  if (!leader.value) return ''
  if (LIBRARIES[leader.value]) return libraryName(leader.value, locale.value)
  return libraryStatus(leader.value)?.name || libraryName(leader.value, locale.value)
})
const resultContact = computed(() => {
  if (!leader.value) return null
  const found = libraryContact(leader.value, step.value === 'restricted-part-result' ? 'copies' : 'licence')
  return { email: found.email || config.supportEmail, general: found.general }
})

const trail = computed(() => [
  sel.useType && t(sel.useType === 'private' ? 'docUsage.useType.private' : 'docUsage.useType.public'),
  sel.scope && t(sel.scope === 'part' ? 'docUsage.scope.part' : 'docUsage.scope.whole'),
  sel.commercial && t(sel.commercial === 'commercial' ? 'docUsage.commercial.commercial' : 'docUsage.commercial.noncommercial'),
].filter(Boolean))
</script>

<template>
  <div class="col">
    <router-link to="/" class="back">{{ t('common.allTopics') }}</router-link>
    <h1 class="h-page">{{ t('docUsage.title') }}</h1>
    <p class="sub">{{ t('docUsage.intro') }}</p>
    <DocLinkBox :hint="t('doc.hint.pouziti')" />

    <section ref="tree" class="tree">
      <div v-if="sel.availability" class="trail">
        <AvailabilityTag :value="sel.availability" />
        <span v-if="sel.fromLink" class="muted">{{ t('docUsage.fromLink') }}</span>
        <template v-for="item in trail" :key="item"><span aria-hidden="true">›</span><b>{{ item }}</b></template>
      </div>

      <template v-if="step === 'availability'">
        <h2>{{ t('docUsage.availabilityQuestion') }}</h2>
        <div class="opts">
          <button
            v-for="key in ['public', 'dnnt', 'library']"
            :key="key"
            type="button"
            class="opt opt--lic"
            :style="{ '--lic-bg': `var(--lic-${key}-bg)`, '--lic-fg': `var(--lic-${key}-fg)` }"
            @click="choose('availability', key)"
          >
            {{ t(`page.pristup.rolet.${key}`) }}
          </button>
        </div>
      </template>

      <template v-if="step === 'public-use-question' || step === 'restricted-use-question'">
        <h2>{{ t('docUsage.usageTopicTitle') }}</h2>
        <template v-if="step === 'public-use-question'">
          <p>{{ t('docUsage.publicUseIntro') }}</p>
          <p>{{ t('docUsage.publicUseLicense') }}</p>
        </template>
        <template v-else-if="sel.availability === 'dnnt'">
          <p>{{ t('docUsage.dnntUseIntro') }}</p>
          <p>{{ t('docUsage.dnntUseLicense') }}</p>
        </template>
        <h3>{{ t('docUsage.useTypeQuestion') }}</h3>
        <p class="sub">{{ t('docUsage.privateVsPublicExplanation') }}</p>
        <div class="opts">
          <button type="button" class="opt" @click="choose('useType', 'private')">{{ t('docUsage.useType.private') }}</button>
          <button type="button" class="opt" @click="choose('useType', 'public')">{{ t('docUsage.useType.public') }}</button>
        </div>
      </template>

      <template v-if="step === 'restricted-scope-question'">
        <h2>{{ t('docUsage.scopeQuestion') }}</h2>
        <div class="opts">
          <button type="button" class="opt" @click="choose('scope', 'part')">{{ t('docUsage.scope.part') }}</button>
          <button type="button" class="opt" @click="choose('scope', 'whole')">{{ t('docUsage.scope.whole') }}</button>
        </div>
      </template>

      <template v-if="step === 'restricted-commercial-question'">
        <h2>{{ t('docUsage.commercialQuestion') }}</h2>
        <p class="sub">{{ t('docUsage.commercialVsNoncommercialExplanation') }}</p>
        <div class="opts">
          <button type="button" class="opt" @click="choose('commercial', 'commercial')">{{ t('docUsage.commercial.commercial') }}</button>
          <button type="button" class="opt" @click="choose('commercial', 'noncommercial')">{{ t('docUsage.commercial.noncommercial') }}</button>
        </div>
      </template>

      <template v-if="isResult">
        <h2>{{ t('docUsage.howToProceed') }}</h2>

        <p v-if="step === 'public-private-result'">{{ t('docUsage.publicPrivateResult') }}</p>

        <template v-if="step === 'public-public-result'">
          <p>{{ t('docUsage.publicPublicResult') }}</p>
          <p>{{ t('docUsage.publicPublicContact') }}</p>
        </template>

        <p v-if="step === 'restricted-whole-result'">
          {{ sel.availability === 'dnnt' ? t('docUsage.restrictedWholeDnnt') : t('docUsage.restrictedWholeLibrary') }}
          <a :href="INTERLIBRARY_LOAN_URL" target="_blank" rel="noopener noreferrer">{{ t('docUsage.interlibrary') }}</a>.
          {{ t('docUsage.restrictedWholeDnntAfterLink') }}
        </p>

        <p v-if="step === 'restricted-part-result'">{{ t('docUsage.restrictedPartIntro') }}</p>

        <p v-if="step === 'restricted-noncommercial-result'">{{ t('docUsage.restrictedNoncommercialResult') }}</p>

        <p v-if="step === 'restricted-commercial-result'">
          {{ sel.availability === 'dnnt' ? t('docUsage.restrictedCommercialDnnt') : t('docUsage.restrictedCommercialLibrary') }}
        </p>

        <template v-if="['public-public-result', 'restricted-noncommercial-result', 'restricted-commercial-result', 'restricted-part-result'].includes(step)">
          <template v-if="leader">
            <p class="small"><b>{{ t('docUsage.contactFor', { name: leaderName }) }}</b></p>
            <a v-if="resultContact.email" class="mail" :href="`mailto:${resultContact.email}`">{{ resultContact.email }}</a>
            <p v-if="resultContact.general" class="sub small">{{ t('docUsage.generalContact') }}</p>
          </template>
          <div v-else class="note">{{ t('docUsage.pasteForContact') }}</div>
        </template>

        <template v-if="step === 'restricted-part-result'">
          <p class="sub">{{ t('docUsage.restrictedPartWarning') }}</p>
          <p>
            {{ t('docUsage.restrictedPartNk') }}
            <a :href="NK_REPRO_SERVICE_URL" target="_blank" rel="noopener noreferrer">{{ t('docUsage.nkReproForm') }}</a>,
            {{ t('docUsage.restrictedPartNkAfterLink') }}
            <a href="mailto:reference@nkp.cz">reference@nkp.cz</a>.
          </p>
        </template>

        <div v-if="sel.useType === 'public'" class="related">
          <router-link class="rel" :to="{ path: '/formular/chci-pouzit-casti-dokumentu-ve-sve-publikaci', query: { from: route.fullPath } }">
            {{ t('docUsage.sendForm') }}
          </router-link>
        </div>
      </template>

      <div v-if="step !== 'availability'">
        <button type="button" class="back" @click="goBack">← {{ t('docUsage.back') }}</button>
      </div>
    </section>

    <LastResort v-if="isResult" :title="t('lastResort.unsure')" form="chci-pouzit-casti-dokumentu-ve-sve-publikaci" />
  </div>
</template>

<style scoped>
.tree { display: grid; gap: 14px; padding: 18px; border-radius: var(--r); background: var(--bg); border: 1px solid var(--border); }
.tree h2 { font-size: 18px; font-weight: 600; }
.tree h3 { font-size: 16px; font-weight: 600; }
.tree p { max-width: 68ch; }
.opts { display: flex; flex-wrap: wrap; gap: 8px; }
.opt { padding: 10px 16px; border-radius: var(--r); border: 1px solid var(--border-strong); background: var(--bg-light); cursor: pointer; font-size: 15px; color: var(--text); display: inline-flex; align-items: center; gap: 8px; }
.opt:hover { border-color: var(--primary); }
.opt--lic { background: var(--lic-bg); color: var(--lic-fg); border-color: color-mix(in srgb, var(--lic-fg) 25%, var(--lic-bg)); font-weight: 600; }
.opt--lic:hover { border-color: var(--lic-fg); }
.tree h2:focus { outline: none; }
.trail { display: flex; flex-wrap: wrap; gap: 6px; font-size: 13px; color: var(--text-3); align-items: center; }
.trail b { color: var(--text); font-weight: 500; }
</style>
