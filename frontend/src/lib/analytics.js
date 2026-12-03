import config from '@/config.js'

const isValidMeasurementId = (id) => {
  if (!id || typeof id !== 'string') return false
  const trimmed = id.trim()
  if (!trimmed) return false
  if (trimmed.startsWith('${') && trimmed.endsWith('}')) return false
  return true
}

let analyticsEnabled = false

export const initAnalytics = () => {
  const measurementId = config.gaMeasurementId
  if (!isValidMeasurementId(measurementId)) return false
  if (typeof window === 'undefined' || typeof document === 'undefined') return false
  if (analyticsEnabled) return true

  window.dataLayer = window.dataLayer || []
  window.gtag = function() { window.dataLayer.push(arguments) }

  window.gtag('js', new Date())
  window.gtag('config', measurementId, { send_page_view: false })

  const script = document.createElement('script')
  script.async = true
  script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`
  document.head.appendChild(script)

  analyticsEnabled = true
  return true
}

export const trackPageView = (path) => {
  if (!analyticsEnabled || typeof window === 'undefined' || typeof document === 'undefined') return
  window.gtag?.('event', 'page_view', {
    page_title: document.title,
    page_location: window.location.href,
    page_path: path,
  })
}
