import { createApp, nextTick } from 'vue'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/400-italic.css'
import '@fontsource/ibm-plex-sans/500.css'
import '@fontsource/ibm-plex-sans/600.css'
import '@fontsource/ibm-plex-sans/700.css'
import './styles/tokens.css'
import './styles/base.css'
import './styles/editor.css'
import App from './App.vue'
import router from './router/index.js'
import { createI18n } from './i18n'
import { initAnalytics, trackPageView } from './lib/analytics.js'

if (initAnalytics()) {
  router.afterEach((to) => nextTick(() => trackPageView(to.fullPath)))
}

createApp(App).use(router).use(createI18n()).mount('#app')
