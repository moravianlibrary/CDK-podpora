import { Node, generateHTML, generateJSON } from '@tiptap/core'
import Image from '@tiptap/extension-image'
import StarterKit from '@tiptap/starter-kit'

const isExternal = (href) => /^https?:\/\//i.test(href || '')

export const CtaButton = Node.create({
  name: 'ctaButton',
  group: 'block',
  atom: true,
  selectable: true,
  draggable: true,

  addAttributes() {
    return {
      href: { default: '/' },
      label: { default: '' },
    }
  },

  parseHTML() {
    return [{
      tag: 'div.md-button-wrapper',
      getAttrs: (element) => {
        const anchor = element.querySelector('a')
        if (!anchor) return false
        const copy = anchor.cloneNode(true)
        copy.querySelectorAll('.expand-icon').forEach((icon) => icon.remove())
        return { href: anchor.getAttribute('href') || '/', label: copy.textContent.trim() }
      },
    }]
  },

  renderHTML({ node }) {
    return ['div', { class: 'md-button-wrapper' },
      ['a', { href: node.attrs.href, class: isExternal(node.attrs.href) ? 'exlink-btn' : 'inlink-btn' }, node.attrs.label]]
  },
})

const StyledImage = Image.extend({
  addAttributes() {
    return { ...this.parent?.(), style: { default: null } }
  },
})

export function editorExtensions() {
  return [
    StarterKit.configure({
      heading: { levels: [3] },
      code: false,
      codeBlock: false,
      blockquote: false,
      horizontalRule: false,
      strike: false,
      underline: false,
      link: {
        openOnClick: false,
        autolink: true,
        defaultProtocol: 'https',
        HTMLAttributes: { target: null, rel: null, class: null },
      },
    }),
    StyledImage.configure({ inline: false }),
    CtaButton,
  ]
}

let cached = null
export function canonicalHtml(html) {
  cached ||= editorExtensions()
  return generateHTML(generateJSON(html || '', cached), cached)
}
