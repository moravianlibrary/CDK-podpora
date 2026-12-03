export const LEGACY_PATHS = {
  '/mzk': '/',
  '/mzk/pristupKDokumentu': '/pristup-k-dokumentu',
  '/mzk/obsahovaChyba': '/obsahova-chyba',
  '/mzk/technickaChyba': '/technicka-chyba',
  '/mzk/dnnt': '/dnnt',
  '/mzk/navrhnoutKDigi': '/navrhnout-k-digitalizaci',
  '/mzk/hledamKonkretniInformaci': '/hledam-konkretni-informaci',
  '/mzk/pouziti-casti-dokumentu': '/pouziti-casti-dokumentu',
  '/mzk/form': '/formular',
  '/portal': '/stav/portal',
}

export function mapLegacyPath(path) {
  if (typeof path !== 'string') return path
  const clean = path.replace(/\/+$/, '') || '/'
  if (LEGACY_PATHS[clean]) return LEGACY_PATHS[clean]
  if (clean.startsWith('/mzk/form/')) return clean.replace('/mzk/form/', '/formular/')
  return path
}
