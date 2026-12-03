import { createRouter, createWebHistory } from 'vue-router'
import { LEGACY_PATHS } from './legacyPaths.js'

import HomePage from '@/pages/help/HomePage.vue'
import AccessPage from '@/pages/help/AccessPage.vue'
import UsagePage from '@/pages/help/UsagePage.vue'
import SearchInfoPage from '@/pages/help/SearchInfoPage.vue'
import TechnicalPage from '@/pages/help/TechnicalPage.vue'
import ContentErrorPage from '@/pages/help/ContentErrorPage.vue'
import DnntPage from '@/pages/help/DnntPage.vue'
import DigitizationPage from '@/pages/help/DigitizationPage.vue'
import FormPage from '@/pages/help/FormPage.vue'
import StatusPage from '@/pages/status/StatusPage.vue'
import NotFoundPage from '@/pages/NotFoundPage.vue'

const legacy = Object.entries(LEGACY_PATHS).map(([path, target]) => ({
  path,
  redirect: (to) => ({ path: target, query: to.query }),
}))

const routes = [
  { path: '/', name: 'Home', component: HomePage },
  { path: '/pristup-k-dokumentu', component: AccessPage },
  { path: '/pouziti-casti-dokumentu', component: UsagePage },
  { path: '/hledam-konkretni-informaci', component: SearchInfoPage },
  { path: '/technicka-chyba', component: TechnicalPage },
  { path: '/obsahova-chyba', component: ContentErrorPage },
  { path: '/dnnt', component: DnntPage },
  { path: '/navrhnout-k-digitalizaci', component: DigitizationPage },
  { path: '/formular/:slug?', name: 'Form', component: FormPage },
  { path: '/stav', name: 'Status', component: StatusPage },
  { path: '/stav/portal', name: 'Shell', component: () => import('@/pages/status/ShellDetailPage.vue') },
  { path: '/stav/:libraryId', name: 'Library', component: () => import('@/pages/status/LibraryDetailPage.vue'), props: true },
  { path: '/admin', name: 'Admin', component: () => import('@/pages/admin/AdminPage.vue') },
  ...legacy,
  { path: '/mzk/form/:slug', redirect: (to) => ({ path: `/formular/${to.params.slug}`, query: to.query }) },
  { path: '/knihovna/:libraryId', redirect: (to) => `/stav/${to.params.libraryId}` },
  { path: '/:pathMatch(.*)*', name: 'NotFound', component: NotFoundPage },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: (to, from, saved) => saved || (to.path === from.path ? false : { top: 0 }),
})

export default router
