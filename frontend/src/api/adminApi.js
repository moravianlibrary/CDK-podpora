import config from '@/config.js'
import { getAccessToken } from './cdk.js'

export class AdminError extends Error {
  constructor(status, message) {
    super(message || `HTTP ${status}`)
    this.status = status
  }
}

async function send(url, options, forceRefresh) {
  const token = await getAccessToken({ forceRefresh })
  if (!token) throw new AdminError(401)
  return fetch(url, {
    ...options,
    headers: { Accept: 'application/json', ...(options.headers || {}), Authorization: `Bearer ${token}` },
  })
}

async function request(url, options = {}) {
  let response = await send(url, options, false)
  if (response.status === 401) response = await send(url, options, true)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new AdminError(response.status, typeof body?.detail === 'string' ? body.detail : '')
  }
  return response
}

const json = async (url, options) => (await request(url, options)).json()

const body = (method, payload) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(payload),
})

const formsAdmin = (path) => `${config.formsApiBase}/admin${path}`
const statusAdmin = (path) => `${config.statusApiBase}/admin${path}`

export const UNRESOLVED_STATUS = 'neřešeno'
export const RESOLVED_STATUS = 'vyřešeno'

export const listSubmissions = async () =>
  (await json(formsAdmin(`/submissions?status=${encodeURIComponent(UNRESOLVED_STATUS)}`))).submissions || []

export const resolveSubmission = (id, resolver, resolutionMethod) =>
  json(formsAdmin(`/submissions/${encodeURIComponent(id)}/status`), body('POST', {
    status: RESOLVED_STATUS,
    resolver,
    resolution_method: resolutionMethod,
  }))

export const setNotice = (message) => json(statusAdmin('/admin_message'), body('POST', { message }))
export const clearNotice = () => json(statusAdmin('/admin_message'), { method: 'DELETE' })
export const monitoringHealth = () => json(statusAdmin('/health'))
export const monitoringLibraries = () => json(statusAdmin('/libraries'))
export const measureNow = (id) => json(statusAdmin(`/entity/${encodeURIComponent(id)}/measure-now`), { method: 'POST' })
export const rebaseline = (id) => json(statusAdmin(`/entity/${encodeURIComponent(id)}/rebaseline`), { method: 'POST' })
export const rebaselineAll = () => json(statusAdmin('/rebaseline-all'), { method: 'POST' })
export const recycleBrowser = () => json(statusAdmin('/recycle-now'), { method: 'POST' })

export async function baselineImage(id, kind = 'baseline') {
  const response = await request(statusAdmin(`/entity/${encodeURIComponent(id)}/baseline/${kind}`))
  return URL.createObjectURL(await response.blob())
}

export async function downloadLog(date, kind) {
  const response = await request(statusAdmin(`/download-log/${date}?kind=${kind}`))
  const blob = await response.blob()
  const match = /filename="?([^";]+)"?/.exec(response.headers.get('content-disposition') || '')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = match?.[1] || `cdk_${date}.${kind === 'text' ? 'log' : 'jsonl'}`
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export const publishContent = async (baseVersion, data, note) =>
  json(formsAdmin('/content'), body('POST', { base_version: baseVersion, data, note }))
export const contentHistory = () => json(formsAdmin('/content/history'))
export const contentVersion = (version) => json(formsAdmin(`/content/versions/${encodeURIComponent(version)}`))
export const measureStatus = (id, since) =>
  json(statusAdmin(`/entity/${encodeURIComponent(id)}/measure-status?since=${encodeURIComponent(since)}`))
