import { describe, expect, it } from 'vitest'
import { availabilityFromLicenses, extractUuid, hasDnntAccess, isAdmin } from '@/api/cdk.js'
import { mapLegacyPath } from '@/router/legacyPaths.js'
import { isValidLink } from '@/content/linkTargets.js'

describe('extractUuid', () => {
  it('finds the document id in a ČDK link', () => {
    expect(extractUuid('https://ceskadigitalniknihovna.cz/view/uuid:0A1B2C3D-0000-1111-2222-333344445555?page=x'))
      .toBe('uuid:0a1b2c3d-0000-1111-2222-333344445555')
  })
  it('returns an empty string when there is none', () => {
    expect(extractUuid('https://example.org/')).toBe('')
    expect(extractUuid(null)).toBe('')
  })
})

describe('availabilityFromLicenses', () => {
  it('is empty without licences', () => expect(availabilityFromLicenses([])).toBe(''))
  it('public wins', () => expect(availabilityFromLicenses(['mzk_public', 'mzk_dnnto'], ['mzk'])).toBe('public'))
  it('dnnto means after login', () => expect(availabilityFromLicenses(['mzk_dnnto'], ['mzk'])).toBe('dnnt'))
  it('anything else is in the library only', () => expect(availabilityFromLicenses(['mzk_onsite'], ['mzk'])).toBe('library'))
})

describe('user roles', () => {
  it('recognises admins by the configured roles', () => {
    expect(isAdmin({ roles: ['kramerius_admin'] })).toBe(true)
    expect(isAdmin({ roles: ['reader'] })).toBe(false)
    expect(isAdmin(null)).toBe(false)
  })
  it('recognises DNNT access by licence', () => {
    expect(hasDnntAccess({ licenses: ['dnnto'] })).toBe(true)
    expect(hasDnntAccess({ licenses: [] })).toBe(false)
  })
})

describe('mapLegacyPath', () => {
  it('maps old addresses to the new ones', () => {
    expect(mapLegacyPath('/mzk/dnnt/')).toBe('/dnnt')
    expect(mapLegacyPath('/mzk/form/abc')).toBe('/formular/abc')
    expect(mapLegacyPath('/stav')).toBe('/stav')
  })
})

describe('isValidLink', () => {
  it('accepts site paths and https addresses only', () => {
    expect(isValidLink('/dnnt')).toBe(true)
    expect(isValidLink('https://www.mzk.cz/')).toBe(true)
    expect(isValidLink('/admin')).toBe(false)
    expect(isValidLink('//evil.example')).toBe(false)
    expect(isValidLink('http://insecure.example')).toBe(false)
    expect(isValidLink('javascript:alert(1)')).toBe(false)
  })
})
