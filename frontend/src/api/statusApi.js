import config from '@/config.js'

const BASE = config.statusApiBase

const apiUrl = (path) => `${BASE}${path}`
class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export async function getJson(path, { signal } = {}) {
  const res = await fetch(apiUrl(path), { signal, headers: { Accept: 'application/json' } })
  if (!res.ok) throw new ApiError(`${res.status} ${res.statusText}`, res.status)
  const type = res.headers.get('content-type') || ''
  if (!type.includes('application/json')) {
    throw new ApiError('Expected JSON', res.status)
  }
  return res.json()
}
