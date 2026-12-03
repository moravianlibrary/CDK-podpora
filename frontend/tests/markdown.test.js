import { describe, expect, it } from 'vitest'
import { parseLabeledSource, renderMarkdown, renderStoredHtml, toEditorHtml } from '@/content/markdown.js'

describe('rendered content is sanitized', () => {
  it('removes scripts and event handlers from Markdown', () => {
    const html = renderMarkdown('Hello <script>alert(1)</script><img src="x" onerror="alert(1)">')
    expect(html).not.toMatch(/<script|onerror/i)
  })

  it('removes javascript: links from Markdown', () => {
    expect(renderMarkdown('[x](javascript:alert(1))')).not.toMatch(/javascript:/i)
  })

  it('removes scripts, handlers and javascript: links from stored HTML', () => {
    const html = renderStoredHtml('<p onclick="x()">a</p><script>x()</script><a href="javascript:x()">b</a>')
    expect(html).not.toMatch(/<script|onclick|javascript:/i)
  })
})

describe('links', () => {
  it('opens external links in a new tab without an opener', () => {
    const html = renderMarkdown('[MZK](https://www.mzk.cz/)')
    expect(html).toContain('target="_blank"')
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it('keeps site links in the same tab', () => {
    expect(renderMarkdown('[Stav](/stav)')).not.toContain('target=')
  })

  it('turns [inbutton:…] into a link to the form, passing its name', () => {
    const html = renderMarkdown('[inbutton:Nahlásit chybu|/mzk/form]')
    expect(html).toContain('class="inlink-btn"')
    expect(html).toContain('href="/formular?name=Nahl%C3%A1sit+chybu"')
  })

  it('adds targets and button icons to stored HTML, and the editor strips them again', () => {
    const shown = renderStoredHtml('<p><a class="exlink-btn" href="https://www.mzk.cz/">MZK</a></p>')
    expect(shown).toContain('target="_blank"')
    expect(shown).toContain('expand-icon')
    const edited = toEditorHtml(shown)
    expect(edited).not.toMatch(/target=|expand-icon/)
  })
})

describe('parseLabeledSource', () => {
  it('splits a text file into its {label} sections', () => {
    expect(parseLabeledSource('{a}\nfirst\n\n{b-2}\nsecond\n')).toEqual({ a: 'first', 'b-2': 'second' })
  })
})
