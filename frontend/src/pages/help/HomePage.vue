<script setup>
import { computed } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import StatusLine from '@/components/help/StatusLine.vue'
import { useI18n } from '@/i18n'
import { DEFAULT_TOPICS, isExternalTopic, topicText } from '@/content/topics.js'
import { editor, effectiveTopics, openPanel } from '@/content/store.js'

const { t } = useI18n()

const topics = computed(() => effectiveTopics(DEFAULT_TOPICS).filter((topic) => !topic.hidden))
const editable = computed(() => editor.active && !editor.preview)
</script>

<template>
  <div class="col">
    <StatusLine />
    <h1 class="h-page">{{ t('home.title') }}</h1>
    <div class="topics-wrap" :class="{ editable, selected: editor.panel?.type === 'topics' }">
      <button v-if="editable" type="button" class="edit-chip" @click="openPanel({ type: 'topics' })">
        <AppIcon name="edit" :size="14" />{{ t('edit.topics.edit') }}
      </button>
      <nav class="topics" :aria-label="t('home.title')">
        <component
          :is="isExternalTopic(topic) ? 'a' : 'router-link'"
          v-for="topic in topics"
          :key="topic.key"
          v-bind="isExternalTopic(topic) ? { href: topic.to, target: '_blank', rel: 'noopener noreferrer' } : { to: topic.to }"
          class="topic"
        >
          <span class="ic"><AppIcon :name="topic.icon" /></span>
          <span class="t">
            <b>{{ topicText(t, topic.key, 'title') }}</b>
            <small v-if="topicText(t, topic.key, 'desc')">{{ topicText(t, topic.key, 'desc') }}</small>
          </span>
          <span class="chev"><AppIcon :name="isExternalTopic(topic) ? 'external' : 'chevron'" :size="16" /></span>
        </component>
      </nav>
    </div>
  </div>
</template>

<style scoped>
.topics-wrap { position: relative; }
.topics-wrap.editable { outline: 2px dashed color-mix(in srgb, var(--primary) 45%, transparent); outline-offset: 6px; border-radius: var(--r); }
.topics-wrap.selected { outline-style: solid; outline-color: var(--primary); }
.edit-chip {
  position: absolute; top: -18px; right: -6px; z-index: 1;
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 8px; font: inherit; font-size: 12.5px; font-weight: 500;
  border-radius: 999px; border: 1px solid var(--primary);
  background: var(--primary); color: var(--on-primary); cursor: pointer;
}
.topics { display: grid; border: 1px solid var(--border); border-radius: var(--r); overflow: hidden; }
.topic { display: flex; align-items: center; gap: 14px; padding: 14px 16px; background: var(--bg); border-top: 1px solid var(--border); text-decoration: none; }
.topic:first-child { border-top: 0; }
.topic:hover { background: var(--bg-light); }
.ic { width: 36px; height: 36px; border-radius: var(--r); background: var(--primary-soft); color: var(--primary); display: grid; place-items: center; flex: 0 0 auto; }
.t { flex: 1; min-width: 0; display: grid; gap: 1px; }
.t b { color: var(--text); font-weight: 500; }
.t small { color: var(--text-3); font-size: 14px; }
.chev { color: var(--text-dis); display: inline-flex; }
</style>
