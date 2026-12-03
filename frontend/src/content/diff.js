import { defaultString } from '@/i18n'
import { defaultBlock } from '@/composables/useMarkdownBlocks.js'
import { renderMarkdown, renderStoredHtml } from './markdown.js'
import { DEFAULT_TOPICS } from './topics.js'

const LOCALES = ['cs', 'en']
const EMPTY = { strings: { cs: {}, en: {} }, blocks: { cs: {}, en: {} }, topics: null }

const entry = (data, kind, locale, key) => {
  const value = data?.[kind]?.[locale]?.[key]
  return value === undefined ? null : value
}

function htmlToText(html) {
  const template = document.createElement('template')
  template.innerHTML = html.replace(/<br\s*\/?>/gi, '\n').replace(/<\/(p|h\d|li|div)>/gi, '</$1>\n')
  template.content.querySelectorAll('.expand-icon').forEach((icon) => icon.remove())
  return template.content.textContent.replace(/\n{3,}/g, '\n\n').trim()
}

function blockView(locale, key, value) {
  const [file, label] = key.split('#')
  const html = value === null ? renderMarkdown(defaultBlock(locale, file, label) ?? '') : renderStoredHtml(value)
  return { html, text: htmlToText(html) }
}

function topicLines(data) {
  const title = (key) =>
    entry(data, 'strings', 'cs', `topic.${key}.title`) ?? defaultString('cs', `topic.${key}.title`) ?? key
  return (data?.topics ?? DEFAULT_TOPICS)
    .map((topic) => `${title(topic.key)} → ${topic.to}${topic.hidden ? ' (skryto)' : ''}`)
    .join('\n')
}

export function diffContent(previous, current) {
  const prev = previous || EMPTY
  const next = current || EMPTY
  const changes = []

  for (const kind of ['strings', 'blocks']) {
    for (const locale of LOCALES) {
      const keys = new Set([...Object.keys(prev[kind]?.[locale] || {}), ...Object.keys(next[kind]?.[locale] || {})])
      for (const key of [...keys].sort()) {
        const a = entry(prev, kind, locale, key)
        const b = entry(next, kind, locale, key)
        if (a === b) continue
        if (kind === 'strings') {
          const fallback = defaultString(locale, key) ?? ''
          changes.push({ kind, locale, key, before: a ?? fallback, after: b ?? fallback, beforeDefault: a === null, afterDefault: b === null })
        } else {
          const before = blockView(locale, key, a)
          const after = blockView(locale, key, b)
          changes.push({
            kind, locale, key,
            before: before.text, after: after.text, beforeHtml: before.html, afterHtml: after.html,
            beforeDefault: a === null, afterDefault: b === null,
          })
        }
      }
    }
  }

  const beforeTopics = topicLines(prev)
  const afterTopics = topicLines(next)
  if (beforeTopics !== afterTopics) {
    changes.push({ kind: 'topics', before: beforeTopics, after: afterTopics, beforeDefault: prev.topics === null, afterDefault: next.topics === null })
  }
  return changes
}

export function wordDiff(before, after) {
  const a = before.split(/(\s+)/).filter(Boolean)
  const b = after.split(/(\s+)/).filter(Boolean)
  if (a.length * b.length > 400000) {
    return [{ type: 'del', text: before }, { type: 'add', text: after }]
  }
  const rows = a.length + 1
  const cols = b.length + 1
  const lcs = new Uint32Array(rows * cols)
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      lcs[i * cols + j] = a[i] === b[j]
        ? lcs[(i + 1) * cols + j + 1] + 1
        : Math.max(lcs[(i + 1) * cols + j], lcs[i * cols + j + 1])
    }
  }
  const parts = []
  const push = (type, text) => {
    const last = parts[parts.length - 1]
    if (last && last.type === type) last.text += text
    else parts.push({ type, text })
  }
  let i = 0
  let j = 0
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      push('same', a[i])
      i += 1
      j += 1
    } else if (lcs[(i + 1) * cols + j] >= lcs[i * cols + j + 1]) {
      push('del', a[i])
      i += 1
    } else {
      push('add', b[j])
      j += 1
    }
  }
  while (i < a.length) push('del', a[i++])
  while (j < b.length) push('add', b[j++])
  return parts
}
