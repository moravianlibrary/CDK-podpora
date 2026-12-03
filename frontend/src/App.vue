<script setup>
import { nextTick, ref, watchEffect } from 'vue'
import { useRouter } from 'vue-router'
import AppHeader from './components/layout/AppHeader.vue'
import EditBar from './components/edit/EditBar.vue'
import { loadContent } from './content/store.js'
import { useI18n } from './i18n'
import { pageTitle } from './composables/usePageTitle.js'

const { t } = useI18n()
loadContent()

const main = ref(null)

watchEffect(() => {
  document.title = pageTitle.value ? `${pageTitle.value} · ${t('app.title')}` : t('app.title')
})

useRouter().afterEach((to, from) => {
  if (!from.matched.length || to.path === from.path) return
  nextTick(() => main.value?.focus({ preventScroll: true }))
})
</script>

<template>
  <AppHeader />
  <main ref="main" class="container main" tabindex="-1">
    <router-view />
  </main>
  <footer class="footer">
    <div class="container sub tiny">{{ t('footer.text') }}</div>
  </footer>
  <EditBar />
</template>

<style scoped>
.main { flex: 1 1 auto; padding-block: 28px 48px; }
.main:focus { outline: none; }
.footer { border-top: 1px solid var(--border); padding-block: 16px; }
</style>
