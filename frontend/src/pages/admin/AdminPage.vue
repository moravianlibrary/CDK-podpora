<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import config from '@/config.js'
import { usePageTitle } from '@/composables/usePageTitle.js'
import { useI18n } from '@/i18n'
import { useCdkUser } from '@/composables/useCdkUser.js'
import AdminSubmissions from '@/components/admin/AdminSubmissions.vue'
import AdminMonitoring from '@/components/admin/AdminMonitoring.vue'
import AdminContentHistory from '@/components/admin/AdminContentHistory.vue'

const { t } = useI18n()
usePageTitle(() => t('admin.title'))
const route = useRoute()
const router = useRouter()
const { user, userLoaded, loggedIn, isAdmin } = useCdkUser()

const tabs = [
  { id: 'submissions', label: 'admin.tab.submissions' },
  { id: 'status', label: 'admin.tab.status' },
  { id: 'content', label: 'admin.tab.content' },
]
const tab = computed(() => (tabs.some((item) => item.id === route.query.tab) ? route.query.tab : 'submissions'))
const select = (id) => router.replace({ query: { ...route.query, tab: id } })
</script>

<template>
  <div class="col col--wide">
    <router-link to="/" class="back">{{ t('common.backToHelp') }}</router-link>
    <h1 class="h-page">{{ t('admin.title') }}</h1>

    <p v-if="!userLoaded" class="sub">{{ t('admin.checking') }}</p>

    <div v-else-if="!loggedIn" class="card gate">
      <p>{{ t('admin.loginNeeded') }}</p>
      <a class="btn" :href="`${config.cdkClientUrl}/`">{{ t('admin.loginAction') }}</a>
    </div>

    <div v-else-if="!isAdmin" class="card gate">
      <p>{{ t('admin.noRole', { name: user.name }) }}</p>
    </div>

    <template v-else>
      <p class="sub small">{{ t('admin.signedInAs', { name: user.name }) }}</p>
      <div class="tabs" role="tablist">
        <button
          v-for="item in tabs"
          :key="item.id"
          type="button"
          role="tab"
          class="tab"
          :aria-selected="tab === item.id"
          @click="select(item.id)"
        >
          {{ t(item.label) }}
        </button>
      </div>
      <AdminSubmissions v-if="tab === 'submissions'" :resolver="user.name" />
      <AdminContentHistory v-else-if="tab === 'content'" />
      <AdminMonitoring v-else />
    </template>
  </div>
</template>

<style scoped>
.gate { padding: 20px; display: flex; flex-direction: column; gap: 14px; align-items: flex-start; }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border); }
.tab {
  padding: 10px 16px;
  border: 0;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  background: none;
  color: var(--text-2);
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
}
.tab:hover { color: var(--primary); }
.tab[aria-selected="true"] { color: var(--text); border-bottom-color: var(--primary); }
</style>
