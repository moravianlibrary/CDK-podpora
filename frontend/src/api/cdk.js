import config from '@/config.js'

const UUID_RE = /uuid:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i

export function extractUuid(input) {
  const match = String(input || '').match(UUID_RE)
  return match ? match[0].toLowerCase() : ''
}

const stripCollection = (entry, collections) => {
  for (const code of collections) {
    if (entry.startsWith(`${code}_`)) return entry.slice(code.length + 1)
  }
  return entry
}

export function availabilityFromLicenses(licenses, collections = []) {
  const names = (licenses || []).map((entry) => stripCollection(String(entry), collections))
  if (!names.length) return ''
  if (names.some((name) => name.includes('public'))) return 'public'
  if (names.some((name) => name === 'dnnto' || name.endsWith('_dnnto'))) return 'dnnt'
  return 'library'
}

const cache = new Map()

export async function resolveDocument(input, { signal } = {}) {
  const uuid = extractUuid(input)
  if (!uuid) return null
  if (cache.has(uuid)) return cache.get(uuid)

  const params = new URLSearchParams({
    q: `pid:"${uuid}"`,
    fl: 'pid,model,title.search,root.title,root.pid,cdk.leader,cdk.collection,cdk.licenses,licenses',
    rows: '1',
  })
  const response = await fetch(`${config.cdkApiUrl}/search?${params}`, { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) throw new Error(`CDK API ${response.status}`)
  const data = await response.json()
  const doc = data?.response?.docs?.[0]
  if (!doc) {
    const result = { uuid, found: false }
    cache.set(uuid, result)
    return result
  }

  const collections = doc['cdk.collection'] || []
  const leader = doc['cdk.leader'] || collections[0] || ''
  const licenses = doc['cdk.licenses'] || doc.licenses || []
  const result = {
    uuid,
    found: true,
    title: doc['title.search'] || doc['root.title'] || '',
    rootTitle: doc['root.title'] || '',
    model: doc.model || '',
    leader,
    collections,
    licenses,
    availability: availabilityFromLicenses(licenses, collections),
  }
  cache.set(uuid, result)
  return result
}

const readStored = (key) => {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

const TOKEN_KEY = 'auth_tokens'
const REFRESH_MARGIN_MS = 30000
let refreshing = null

async function refreshTokens(refreshToken) {
  try {
    const response = await fetch(`${config.cdkApiUrl}/auth/token`, {
      method: 'POST',
      body: new URLSearchParams({ refresh_token: refreshToken, grant_type: 'refresh_token' }),
    })
    if (!response.ok) return null
    const data = await response.json()
    if (!data?.access_token) return null
    const next = {
      accessToken: data.access_token,
      refreshToken: data.refresh_token || refreshToken,
      tokenType: data.token_type,
      expiresAt: Date.now() + (Number(data.expires_in) || 0) * 1000,
    }
    localStorage.setItem(TOKEN_KEY, JSON.stringify(next))
    return next.accessToken
  } catch {
    return null
  }
}

export async function getAccessToken({ forceRefresh = false } = {}) {
  const tokens = readStored(TOKEN_KEY)
  if (!tokens?.accessToken) return null
  const fresh = !tokens.expiresAt || tokens.expiresAt - REFRESH_MARGIN_MS > Date.now()
  if (fresh && !forceRefresh) return tokens.accessToken
  if (!tokens.refreshToken) return fresh ? tokens.accessToken : null
  refreshing ??= refreshTokens(tokens.refreshToken).finally(() => { refreshing = null })
  return refreshing
}

export async function fetchCdkUser() {
  const token = await getAccessToken()
  if (!token) return null

  try {
    const response = await fetch(`${config.cdkApiUrl}/user?sessionAttributes=true`, {
      headers: { Accept: 'application/json', Authorization: `Bearer ${token}` },
    })
    if (!response.ok) return null
    const session = await response.json()
    if (!session?.authenticated) return null
    return {
      name: session.name || session.session?.displayName || '',
      email: session.email || session.session?.email || '',
      licenses: Array.from(new Set(session.licenses || [])),
      roles: Array.from(new Set(session.roles || [])),
      affiliation: session.session?.eduPersonScopedAffiliation || '',
    }
  } catch {
    const cached = readStored('auth_user')
    return cached?.name ? { name: cached.name, email: cached.email || '', licenses: cached.licenses || [], roles: [], affiliation: '' } : null
  }
}

export const isAdmin = (user) =>
  Boolean(user?.roles?.some((role) => config.adminRoles.includes(role)))

export const hasDnntAccess = (user) =>
  Boolean(user?.licenses?.some((license) => /dnnto/.test(license)))

export function documentIdFromReferrer() {
  if (typeof document === 'undefined' || !document.referrer) return ''
  try {
    const ref = new URL(document.referrer)
    if (ref.origin !== window.location.origin) return ''
    return extractUuid(ref.pathname + ref.search)
  } catch {
    return ''
  }
}
