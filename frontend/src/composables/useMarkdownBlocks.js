import { computed } from 'vue'
import { parseLabeledSource, renderMarkdown, renderStoredHtml } from '@/content/markdown.js'
import { override } from '@/content/store.js'
import { useI18n } from '@/i18n'

const modules = import.meta.glob('../texts/**/*.md', { query: '?raw', import: 'default', eager: true })
const parsed = new Map()

function defaultSections(locale, file) {
  const id = `${locale}/${file}`
  if (!parsed.has(id)) parsed.set(id, parseLabeledSource(modules[`../texts/${id}`] || ''))
  return parsed.get(id)
}

export const blockKey = (file, label) => `${file}#${label}`

export function defaultBlock(locale, file, label) {
  return defaultSections(locale, file)[label] ?? null
}

export function blockHtml(locale, file, label) {
  const key = blockKey(file, label)
  for (const loc of [locale, 'cs']) {
    const edited = override('blocks', loc, key)
    if (edited !== null) return renderStoredHtml(edited)
    const fallback = defaultBlock(loc, file, label)
    if (fallback !== null) return renderMarkdown(fallback)
  }
  return ''
}

export function useMarkdownBlocks(file) {
  const { locale } = useI18n()
  return computed(() => {
    const labels = new Set([
      ...Object.keys(defaultSections('cs', file)),
      ...Object.keys(defaultSections(locale.value, file)),
    ])
    const blocks = {}
    for (const label of labels) {
      blocks[label] = { html: blockHtml(locale.value, file, label), file, label }
    }
    return blocks
  })
}
