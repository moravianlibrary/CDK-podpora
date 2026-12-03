<script setup>
import { computed, reactive, watch } from 'vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import StringField from './StringField.vue'
import { useI18n } from '@/i18n'
import { isValidLink as validLink, linkTargets } from '@/content/linkTargets.js'
import { effectiveTopics, setDraft, setDraftTopics } from '@/content/store.js'
import { DEFAULT_TOPICS, TOPIC_ICONS, topicText, topicTextKey } from '@/content/topics.js'

const { t } = useI18n()

const DEFAULT_KEYS = new Set(DEFAULT_TOPICS.map((topic) => topic.key))
const CUSTOM = '__custom__'

const clone = (value) => JSON.parse(JSON.stringify(value))
const topics = reactive(clone(effectiveTopics(DEFAULT_TOPICS)))
const customLink = reactive({})

const linkOptions = computed(() => linkTargets(t))
const isKnownLink = (to) => linkOptions.value.some((option) => option.to === to)
topics.forEach((topic) => { if (!isKnownLink(topic.to)) customLink[topic.key] = true })


watch(topics, (list) => {
  if (list.every((topic) => validLink(topic.to))) setDraftTopics(clone(list), DEFAULT_TOPICS)
}, { deep: true })

function chooseLink(topic, value) {
  if (value === CUSTOM) {
    customLink[topic.key] = true
    return
  }
  customLink[topic.key] = false
  topic.to = value
}

function move(index, delta) {
  const target = index + delta
  if (target < 0 || target >= topics.length) return
  const [item] = topics.splice(index, 1)
  topics.splice(target, 0, item)
}

function add() {
  const key = `vlastni-${Math.random().toString(36).slice(2, 7)}`
  topics.push({ key, icon: 'book', to: '/', hidden: false })
  setDraft('strings', 'cs', topicTextKey(key, 'title'), t('edit.topics.newTitle'), null)
  setDraft('strings', 'en', topicTextKey(key, 'title'), 'New topic', null)
}

function remove(index) {
  const [topic] = topics.splice(index, 1)
  for (const locale of ['cs', 'en']) {
    for (const field of ['title', 'desc']) setDraft('strings', locale, topicTextKey(topic.key, field), null, null)
  }
}

function resetAll() {
  setDraftTopics(null, DEFAULT_TOPICS)
  topics.splice(0, topics.length, ...clone(DEFAULT_TOPICS))
}
</script>

<template>
  <div class="te">
    <div v-for="(topic, index) in topics" :key="topic.key" class="te-item" :class="{ hidden: topic.hidden }">
      <div class="te-head">
        <span class="te-ic"><AppIcon :name="topic.icon" :size="18" /></span>
        <b class="te-title">{{ topicText(t, topic.key, 'title') || topic.key }}</b>
        <button type="button" class="icon-btn" :aria-label="t('edit.topics.up')" :title="t('edit.topics.up')" :disabled="index === 0" @click="move(index, -1)">↑</button>
        <button type="button" class="icon-btn" :aria-label="t('edit.topics.down')" :title="t('edit.topics.down')" :disabled="index === topics.length - 1" @click="move(index, 1)">↓</button>
      </div>

      <StringField :id="topicTextKey(topic.key, 'title')" :label="t('edit.topics.name')" />
      <StringField :id="topicTextKey(topic.key, 'desc')" :label="t('edit.topics.desc')" />

      <div class="te-grid">
        <label class="te-field">
          <span>{{ t('edit.topics.icon') }}</span>
          <select v-model="topic.icon" class="ed-input">
            <option v-for="icon in TOPIC_ICONS" :key="icon" :value="icon">{{ icon }}</option>
          </select>
        </label>
        <label class="te-field">
          <span>{{ t('edit.topics.link') }}</span>
          <select class="ed-input" :value="customLink[topic.key] ? CUSTOM : topic.to" @change="chooseLink(topic, $event.target.value)">
            <option v-for="option in linkOptions" :key="option.to" :value="option.to">{{ option.label }}</option>
            <option :value="CUSTOM">{{ t('edit.topics.customLink') }}</option>
          </select>
        </label>
      </div>
      <label v-if="customLink[topic.key]" class="te-field">
        <input v-model.trim="topic.to" class="ed-input" :class="{ invalid: !validLink(topic.to) }" type="text" placeholder="https://…" />
        <span class="sub tiny" :class="{ err: !validLink(topic.to) }">
          {{ validLink(topic.to) ? t('edit.topics.customHint') : t('edit.topics.invalidLink') }}
        </span>
      </label>

      <div class="te-foot">
        <label class="te-check"><input v-model="topic.hidden" type="checkbox" /> {{ t('edit.topics.hidden') }}</label>
        <button v-if="!DEFAULT_KEYS.has(topic.key)" type="button" class="link-btn danger" @click="remove(index)">{{ t('edit.topics.remove') }}</button>
      </div>
    </div>

    <div class="te-actions">
      <button type="button" class="btn btn--sm" @click="add">+ {{ t('edit.topics.add') }}</button>
      <button type="button" class="link-btn" @click="resetAll">{{ t('edit.topics.resetAll') }}</button>
    </div>
  </div>
</template>

<style scoped>
.te { display: grid; gap: 14px; }
.te-item { display: grid; gap: 6px; padding: 12px; border: 1px solid var(--border); border-radius: var(--r); background: var(--bg); }
.te-item.hidden { background: var(--bg-light); }
.te-item.hidden .te-title { color: var(--text-3); text-decoration: line-through; }
.te-head { display: flex; align-items: center; gap: 8px; }
.te-ic { width: 30px; height: 30px; border-radius: var(--r-sm); background: var(--primary-soft); color: var(--primary); display: grid; place-items: center; flex: 0 0 auto; }
.te-title { flex: 1; min-width: 0; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.icon-btn { width: 30px; height: 30px; border: 1px solid var(--border-strong); border-radius: var(--r-sm); background: var(--bg); cursor: pointer; font-size: 15px; }
.icon-btn:disabled { opacity: .4; cursor: default; }
.te-grid { display: grid; grid-template-columns: 1fr 2fr; gap: 8px; }
.te-field { display: grid; gap: 4px; font-size: 13px; color: var(--text-3); }
.te-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding-top: 4px; }
.te-check { display: inline-flex; align-items: center; gap: 6px; font-size: 14px; }
.te-actions { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.err { color: #c42b22; }
@media (max-width: 480px) { .te-grid { grid-template-columns: 1fr; } }
</style>
