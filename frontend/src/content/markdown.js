import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { mapLegacyPath } from '@/router/legacyPaths.js'

marked.setOptions({ breaks: true })

DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName === 'A' && node.getAttribute('target') === '_blank') {
    node.setAttribute('rel', 'noopener noreferrer')
  }
})
const sanitize = (html) => DOMPurify.sanitize(html, { ADD_ATTR: ['target'] })

const isExternalLink = (href) =>
  typeof href === 'string' && /^(?:[a-z][\w+.-]*:)?\/\//i.test(href.trim())

marked.use({
  renderer: {
    link(token) {
      const html = marked.Renderer.prototype.link.call(this, token)
      if (!isExternalLink(token?.href) || html.includes('target="_blank"')) return html
      return html.replace('<a ', '<a target="_blank" rel="noopener noreferrer" ')
    },
  },
})

const BUTTON_PATTERN = /\[(inbutton|exbutton):(.*?)\|(.*?)\]/g

const ICON_EXTERNAL = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
const ICON_INTERNAL = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'

export function withBasePath(path) {
  if (typeof path !== 'string' || !path.startsWith('/')) return path
  const basePath = import.meta.env.BASE_URL || '/'
  if (basePath === '/' || path.startsWith(basePath)) return path
  return `${basePath}${path.replace(/^\/+/, '')}`
}

function resolveInternalHref(label, href) {
  const [rawPath, search = ''] = href.trim().split('?')
  const path = mapLegacyPath(rawPath)
  const params = new URLSearchParams(search)
  if (path === '/formular' && label && !params.has('name')) params.set('name', label)
  const query = params.toString()
  return withBasePath(query ? `${path}?${query}` : path)
}

function transformButtons(src) {
  return src.replace(BUTTON_PATTERN, (_, type, label, href) => {
    const isExternal = type === 'exbutton'
    const text = label.trim()
    const target = isExternal ? ' target="_blank" rel="noopener noreferrer"' : ''
    const resolved = isExternal ? href.trim() : resolveInternalHref(text, href)
    const className = isExternal ? 'exlink-btn' : 'inlink-btn'
    const icon = isExternal ? ICON_EXTERNAL : ICON_INTERNAL
    return `<div class="md-button-wrapper"><a href="${resolved}" class="${className}"${target}>${text}<span class="expand-icon">${icon}</span></a></div>`
  })
}

export function renderMarkdown(src) {
  if (typeof src !== 'string' || !src.trim()) return ''
  let html = marked.parse(transformButtons(src))
  html = html.replace(/src="([^"]+)"/g, (full, value) =>
    isExternalLink(value) || value.startsWith('data:') ? full : `src="${withBasePath(value)}"`,
  )
  return sanitize(html)
}

export function parseLabeledSource(src) {
  const re = /^\{([\w-]+)\}\s*$/gm
  const text = String(src || '')
  const matches = [...text.matchAll(re)]
  const sections = {}
  matches.forEach((match, i) => {
    const start = match.index + match[0].length
    const end = i + 1 < matches.length ? matches[i + 1].index : text.length
    sections[match[1]] = text.slice(start, end).replace(/^\n/, '').trimEnd()
  })
  return sections
}

export function parseLabeledMarkdown(src) {
  return Object.fromEntries(
    Object.entries(parseLabeledSource(src)).map(([label, source]) => [label, renderMarkdown(source)]),
  )
}

export const isStoredHtml = (value) => typeof value === 'string' && /^\s*</.test(value)

function stripBasePath(path) {
  const basePath = import.meta.env.BASE_URL || '/'
  if (basePath === '/' || typeof path !== 'string' || !path.startsWith(basePath)) return path
  return `/${path.slice(basePath.length)}`
}

function transform(html, fn) {
  const template = document.createElement('template')
  template.innerHTML = html
  fn(template.content)
  return template.innerHTML
}

export function renderStoredHtml(value) {
  if (!isStoredHtml(value)) return renderMarkdown(value)
  return transform(sanitize(value), (root) => {
    root.querySelectorAll('a[href]').forEach((a) => {
      const href = a.getAttribute('href')
      if (isExternalLink(href)) {
        a.setAttribute('target', '_blank')
        a.setAttribute('rel', 'noopener noreferrer')
      } else {
        a.setAttribute('href', withBasePath(href))
        a.removeAttribute('target')
        a.removeAttribute('rel')
      }
      if ((a.classList.contains('inlink-btn') || a.classList.contains('exlink-btn')) && !a.querySelector('.expand-icon')) {
        const icon = document.createElement('span')
        icon.className = 'expand-icon'
        icon.innerHTML = isExternalLink(href) ? ICON_EXTERNAL : ICON_INTERNAL
        a.append(icon)
      }
    })
    root.querySelectorAll('img[src]').forEach((img) => {
      const src = img.getAttribute('src')
      if (!isExternalLink(src) && !src.startsWith('data:')) img.setAttribute('src', withBasePath(src))
    })
  })
}

export function toEditorHtml(html) {
  return transform(html || '', (root) => {
    root.querySelectorAll('.expand-icon').forEach((icon) => icon.remove())
    root.querySelectorAll('a[href]').forEach((a) => {
      a.setAttribute('href', stripBasePath(a.getAttribute('href')))
      a.removeAttribute('target')
      a.removeAttribute('rel')
    })
    root.querySelectorAll('img[src]').forEach((img) => img.setAttribute('src', stripBasePath(img.getAttribute('src'))))
  })
}
