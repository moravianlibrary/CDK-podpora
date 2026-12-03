export const DEFAULT_TOPICS = [
  { key: 'pristup', icon: 'lock', to: '/pristup-k-dokumentu', hidden: false },
  { key: 'pouziti', icon: 'copy', to: '/pouziti-casti-dokumentu', hidden: false },
  { key: 'hledam', icon: 'search', to: '/hledam-konkretni-informaci', hidden: false },
  { key: 'technicka', icon: 'alert', to: '/technicka-chyba', hidden: false },
  { key: 'obsah', icon: 'edit', to: '/obsahova-chyba', hidden: false },
  { key: 'dnnt', icon: 'list', to: '/dnnt', hidden: false },
  { key: 'digi', icon: 'book', to: '/navrhnout-k-digitalizaci', hidden: false },
]

export const TOPIC_ICONS = ['lock', 'copy', 'search', 'alert', 'edit', 'list', 'book', 'check', 'bang', 'external']

export const isExternalTopic = (topic) => /^https:\/\//.test(topic.to || '')

export const topicTextKey = (key, field) => `topic.${key}.${field}`

export function topicText(t, key, field) {
  const id = topicTextKey(key, field)
  const text = t(id)
  return text === id ? '' : text
}
