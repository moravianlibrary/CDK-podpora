export const OK = 'OK'
const MOZNY_PROBLEM = 'MOZNY_PROBLEM'
const VYPADEK = 'VYPADEK'
const UNKNOWN = 'UNKNOWN'

const VARS = {
  [OK]: 'var(--status-ok)',
  [MOZNY_PROBLEM]: 'var(--status-warn)',
  [VYPADEK]: 'var(--status-down)',
  [UNKNOWN]: 'var(--status-unknown)',
  GAP: 'var(--status-unknown)',
}

const ICONS = {}

const LABELLED = new Set([OK, MOZNY_PROBLEM, VYPADEK, UNKNOWN, 'GAP'])
export const statusLabel = (t, s) => t(`status.label.${LABELLED.has(s) ? s : UNKNOWN}`)
export const statusColor = (s) => VARS[s] ?? VARS[UNKNOWN]
export const statusIcon = (s) => ICONS[s] ?? null

const RANK = { [VYPADEK]: 0, [MOZNY_PROBLEM]: 1, [UNKNOWN]: 2, [OK]: 3 }
export const severityRank = (s) => RANK[s] ?? 2

const FAULT_SENTENCES = new Set(['slow_imageserver', 'slow_backend', 'imageserver', 'source_backend', 'timeout', 'cdk_index'])

export function libraryStatusSentence(t, status, fault) {
  if (status === OK) return t('status.sentence.ok')
  if (status === UNKNOWN) return ''
  if (FAULT_SENTENCES.has(fault)) return t(`status.sentence.${fault}`)
  if (status === MOZNY_PROBLEM) return t('status.sentence.slow')
  if (status === VYPADEK) return t('status.sentence.source_backend')
  return ''
}

export function errorLabel(t, error) {
  if (error === null || error === undefined || error === '') return ''
  const code = String(error)
  const httpStatus = code.match(/\bhttp[_\s-]?(\d{3})\b/i)
  if (httpStatus) return t('status.err.http', { code: httpStatus[1] })
  if (/timeout|timed[_ -]?out|deadline/i.test(code)) return t('status.err.timeout')
  if (/not_an_image/i.test(code)) return t('status.err.image')
  if (/missing_key|too_small|invalid_json|too_few_results/i.test(code)) return t('status.err.invalid')
  return t('status.err.other')
}

export const numberLocale = (locale) => (locale === 'en' ? 'en-GB' : 'cs-CZ')

export function formatPercent(value, locale) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return new Intl.NumberFormat(numberLocale(locale), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(Number(value))
}

export function formatValue(value, unit, locale) {
  if (value === null || value === undefined) return '—'
  const tag = numberLocale(locale)
  if (unit === 'records') return new Intl.NumberFormat(tag).format(value)
  if (unit === 's') {
    const numericValue = Number(value)
    if (!Number.isFinite(numericValue)) return '—'
    if (numericValue > 0 && numericValue < 0.1) return `< ${new Intl.NumberFormat(tag).format(0.1)} s`
    const digits = Math.abs(numericValue) < 10 ? 1 : 0
    return `${new Intl.NumberFormat(tag, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(numericValue)} s`
  }
  return String(value)
}

export function formatAgo(t, seconds) {
  if (seconds === null || seconds === undefined) return ''
  if (seconds < 90) return t('status.ago.now')
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return t('status.ago.min', { n: minutes })
  const hours = Math.round(minutes / 60)
  return hours < 24 ? t('status.ago.hours', { n: hours }) : t('status.ago.days', { n: Math.round(hours / 24) })
}
