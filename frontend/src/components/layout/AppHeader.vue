<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import config from '@/config.js'
import { useI18n } from '@/i18n'
import { useCdkUser } from '@/composables/useCdkUser.js'

const { t, locale, setLocale } = useI18n()
const route = useRoute()
const { isAdmin } = useCdkUser()

const base = import.meta.env.BASE_URL
const langOpen = ref(false)
const menuOpen = ref(false)
const langRoot = ref(null)
const menuRoot = ref(null)

const languages = [
  { code: 'cs', name: 'Čeština', flag: `${base}img/flag_cs.png` },
  { code: 'en', name: 'English', flag: `${base}img/flag_en.png` },
]
const current = computed(() => languages.find((lang) => lang.code === locale.value) || languages[0])

const onStatus = computed(() => route.path.startsWith('/stav'))
const onAdmin = computed(() => route.path.startsWith('/admin'))
const onHelp = computed(() => !onStatus.value && !onAdmin.value)
const cdk = config.cdkClientUrl
const links = computed(() => ({
  collections: `${cdk}/search?customSearch=${encodeURIComponent('model:collection')}`,
  about: `${cdk}/pages/about`,
}))

function chooseLanguage(code) {
  setLocale(code)
  langOpen.value = false
}

function onDocumentClick(event) {
  if (langOpen.value && !langRoot.value?.contains(event.target)) langOpen.value = false
  if (menuOpen.value && !menuRoot.value?.contains(event.target)) menuOpen.value = false
}

function onKey(event) {
  if (event.key === 'Escape') {
    langOpen.value = false
    menuOpen.value = false
  }
}

watch(() => route.fullPath, () => { menuOpen.value = false })
onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <header class="app-header">
    <div class="left">
      <a class="logo" :href="`${cdk}/`" :aria-label="t('header.cdkHome')">
        <picture>
          <source :srcset="`${base}img/cdk-logo-dark.svg`" media="(prefers-color-scheme: dark)" />
          <img :src="`${base}img/cdk-logo.svg`" alt="Česká digitální knihovna" />
        </picture>
      </a>
    </div>


    <nav class="right" :aria-label="t('header.navigation')">
      <a :href="links.collections" class="nav-link desktop-only">{{ t('header.collections') }}</a>
      <a :href="links.about" class="nav-link desktop-only">{{ t('header.about') }}</a>
      <router-link to="/" class="nav-link desktop-only" :class="{ active: onHelp }">{{ t('nav.help') }}</router-link>
      <router-link to="/stav" class="nav-link desktop-only" :class="{ active: onStatus }">{{ t('nav.status') }}</router-link>
      <router-link v-if="isAdmin" to="/admin" class="nav-link desktop-only" :class="{ active: onAdmin }">{{ t('nav.admin') }}</router-link>

      <div ref="langRoot" class="lang" :class="{ expanded: langOpen }">
        <button
          type="button"
          class="outlined lang-btn"
          aria-haspopup="listbox"
          :aria-expanded="langOpen"
          :aria-label="t('header.language')"
          @click="langOpen = !langOpen"
        >
          <img class="flag" :src="current.flag" :alt="current.name" />
          <svg class="chevron" width="12" height="12" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" /></svg>
        </button>
        <div v-show="langOpen" class="dropdown lang-list" role="listbox" :aria-label="t('header.language')">
          <button
            v-for="lang in languages"
            :key="lang.code"
            type="button"
            role="option"
            class="lang-item"
            :aria-selected="lang.code === locale"
            @click="chooseLanguage(lang.code)"
          >
            <img class="flag" :src="lang.flag" alt="" />
            <span>{{ lang.name }}</span>
          </button>
        </div>
      </div>

      <div ref="menuRoot" class="menu mobile-only">
        <button
          type="button"
          class="outlined icon-btn"
          :class="{ open: menuOpen }"
          aria-haspopup="menu"
          :aria-expanded="menuOpen"
          aria-controls="header-mobile-menu"
          :aria-label="t('header.menu')"
          @click="menuOpen = !menuOpen"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" /></svg>
        </button>
        <div v-show="menuOpen" id="header-mobile-menu" class="dropdown mobile-menu">
          <router-link to="/" :class="{ active: onHelp }">{{ t('nav.help') }}</router-link>
          <router-link to="/stav" :class="{ active: onStatus }">{{ t('nav.status') }}</router-link>
          <router-link v-if="isAdmin" to="/admin" :class="{ active: onAdmin }">{{ t('nav.admin') }}</router-link>
          <a :href="links.collections">{{ t('header.collections') }}</a>
          <a :href="links.about">{{ t('header.about') }}</a>
        </div>
      </div>
    </nav>
  </header>
</template>

<style scoped>
.app-header {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 16px;
  height: 50px;
  padding: 7px 11px;
  background: var(--bg);
  position: relative;
  z-index: 20;
}

.left { display: flex; align-items: center; flex: 0 0 auto; }
.logo { display: flex; align-items: center; }
.logo img { height: 36px; width: auto; display: block; }


.right { display: flex; align-items: center; gap: 22px; flex: 0 0 auto; margin-left: auto; }

.nav-link {
  color: var(--text-btn);
  font-size: 14px;
  font-weight: 500;
  line-height: 16px;
  text-decoration: none;
  white-space: nowrap;
}
.nav-link:hover, .nav-link.active { text-decoration: underline; }

.outlined {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 14px;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--r);
  color: var(--text-btn);
  cursor: pointer;
  font-size: 14px;
  text-decoration: none;
}
.outlined:hover { background: var(--bg-light); }

.lang, .menu { position: relative; }
.lang-btn { padding: 0 12px; }
.lang.expanded .lang-btn { border-color: var(--primary); }
.lang.expanded .chevron { transform: rotate(180deg); }
.chevron { transition: transform .2s; }
.flag { width: 15px; height: 15px; border-radius: 50%; object-fit: cover; display: block; }

.dropdown {
  position: absolute;
  top: calc(100% + 4px);
  right: 0;
  background: var(--bg);
  border: 1px solid var(--primary);
  border-radius: var(--r);
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);
  overflow: hidden;
  z-index: 30;
}
.lang-list { width: 200px; padding: 4px 0; }
.lang-item {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 9px 14px;
  border: 0;
  background: none;
  cursor: pointer;
  font-size: 14px;
  color: var(--text);
  text-align: left;
}
.lang-item:hover, .lang-item[aria-selected="true"] { background: var(--bg-light); }

.icon-btn { padding: 0; width: 38px; justify-content: center; }
.icon-btn.open { background: var(--primary); border-color: var(--primary); color: var(--on-primary); }
.mobile-menu { width: 220px; display: flex; flex-direction: column; gap: 14px; padding: 16px; border-color: var(--border-strong); font-size: 14px; }
.mobile-menu a { color: var(--text-btn); text-decoration: none; font-weight: 500; }
.mobile-menu a:hover, .mobile-menu a.active { text-decoration: underline; }

.mobile-only { display: none; }

@media (max-width: 1100px) {
  .right { gap: 14px; }
}

@media (max-width: 1051px), (hover: none), (pointer: coarse) {
  .app-header { height: 56px; padding: 8px 12px; }
  .logo img { height: 40px; }
}

@media (max-width: 980px) {
  .desktop-only { display: none; }
  .mobile-only { display: block; }
  .right { gap: 8px; }
}

@media (max-width: 767px) {
  .app-header { height: 56px; padding: 10px 12px; }
  .outlined { height: 38px; }
}
</style>
