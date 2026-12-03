import { listForms } from '@/data/forms.js'
import { DEFAULT_TOPICS, topicText } from './topics.js'

export function linkTargets(t) {
  return [
    ...DEFAULT_TOPICS.map((topic) => ({ to: topic.to, label: topicText(t, topic.key, 'title') || topic.to })),
    { to: '/stav', label: t('edit.topics.statusPage') },
    ...listForms().map((form) => ({ to: `/formular/${form.slug}`, label: t('edit.topics.form', { title: form.title ? t(form.title) : form.slug }) })),
  ]
}

export const isValidLink = (to) =>
  typeof to === 'string' && ((/^\/(?!\/)/.test(to) && !to.startsWith('/admin')) || /^https:\/\/\S+$/.test(to))
