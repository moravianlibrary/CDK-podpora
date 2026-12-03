const FILE_PAGE_TITLES = {
  'document-access.md': 'page.pristup.title',
  'dnnt.md': 'page.dnnt.title',
  'content-error.md': 'page.obsahovaChyba.title',
  'technical-error.md': 'page.technickaChyba.title',
  'finding-information.md': 'page.hledamInfo.title',
  'suggest-digitization.md': 'page.digi.title',
}

export const pageTitleKey = (file) => FILE_PAGE_TITLES[file] || 'edit.block.title'

const shorten = (text, max = 60) => (text.length > max ? `${text.slice(0, max - 1)}…` : text)

export function describeChange(t, change) {
  if (change.kind === 'topics') return t('edit.change.topics')
  if (change.kind === 'blocks') {
    const [file, label] = change.key.split('#')
    return t('edit.block.section', { page: t(pageTitleKey(file)), label })
  }
  return t('edit.change.string', { text: shorten(t(change.key)) })
}
