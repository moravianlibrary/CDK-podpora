import config from "@/config.js"

const removeDiacritics = value =>
  value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .normalize('NFC')

const normalizeForLookup = value => {
  if (!value) return ''
  return removeDiacritics(String(value))
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

const API_BASE_URL = config.formsApiBase

const commonFields = [
  {
    key: 'name',
    label: 'formDef.field.name',
    type: 'text',
    required: true,
    placeholder: 'formDef.field.name.placeholder'
  },
  {
    key: 'email',
    label: 'formDef.field.email',
    type: 'email',
    required: true,
    placeholder: 'formDef.field.email.placeholder'
  },
]

const API_ENDPOINT = `${API_BASE_URL}/submit`

const definitions = [
  {
    name: 'formDef.dostupnost.name',
    slug: 'dokument-ma-mit-jinou-dostupnost',
    aliases: ["Myslím si, že by dokument měl mít jinou dostupnost", "I think the document should have different availability"],
    title: 'formDef.dostupnost.title',
    intro: '',
    endpoint: API_ENDPOINT,
    submitLabel: 'formDef.submitDefault',
    fields: [
      ...commonFields.slice(0, 2),
      {
        key: 'documentUrl',
        label: 'formDef.field.documentUrl',
        type: 'url',
        required: true,
        placeholder: 'formDef.field.documentUrl.placeholder'
      },
      {
        key: 'rquestedAccess',
        label: 'formDef.field.requestedAccess',
        type: 'select',
        required: true,
        options: [
          { value: 'public', label: 'formDef.option.public' },
          { value: 'dnnt', label: 'formDef.option.dnnt' },
          { value: 'restricted', label: 'formDef.option.restricted' }
        ]
      },
      {
        key: 'reason',
        label: 'formDef.field.reason',
        type: 'textarea',
        required: true,
        rows: 4,
        placeholder: 'formDef.field.reason.placeholder'
      }
    ]
  },
  {
    name: 'formDef.vyhledavani.name',
    slug: 'mam-problem-s-vyhledavanim-v-textu-dokumentu',
    aliases: ["Mám problém s vyhledáváním v textu dokumentu", "I have a problem searching the text of a document"],
    title: 'formDef.vyhledavani.title',
    intro: '',
    endpoint: API_ENDPOINT,
    submitLabel: 'formDef.submitDefault',
    fields: [
      ...commonFields.slice(0, 2),
      {
        key: 'documentUrl',
        label: 'formDef.field.documentUrl',
        type: 'url',
        required: true,
        placeholder: 'formDef.field.documentUrl.placeholder'
      },
      {
        key: 'reason',
        label: 'formDef.field.descProblem',
        type: 'textarea',
        required: true,
        rows: 4,
        placeholder: 'formDef.field.descProblem.placeholder'
      }
    ]
  },
  {
    name: 'formDef.dnnt.name',
    slug: 'formular-pro-navrh-dnnt',
    aliases: ['Návrh na zařazení do DNNT', 'Formulář pro návrh DNNT', 'DNNT proposal form'],
    title: 'formDef.dnnt.title',
    intro: 'formDef.dnnt.intro',
    endpoint: API_ENDPOINT,
    submitLabel: 'formDef.submitProposal',
    fields: [
      ...commonFields.slice(0, 2),
      {
        key: 'publicationInfo',
        label: 'formDef.field.publicationInfo',
        type: 'number',
        placeholder: 'formDef.field.publicationInfo.placeholder'
      },
      {
        key: 'documentUrl',
        label: 'formDef.field.documentUrl',
        type: 'url',
        required: true,
        placeholder: 'formDef.field.documentUrl.placeholder'
      },
    ]
  },
  {
    name: 'formDef.pouziti.name',
    slug: 'chci-pouzit-casti-dokumentu-ve-sve-publikaci',
    aliases: ["Chci použít části dokumentu", "I want to use parts of a document"],
    title: 'formDef.pouziti.title',
    intro: 'formDef.pouziti.intro',
    endpoint: API_ENDPOINT,
    submitLabel: 'formDef.submitDefault',
    fields: [
      ...commonFields.slice(0, 2),

      {
        key: 'documentUrl',
        label: 'formDef.field.documentUrlPage',
        type: 'url',
        repeatable: true,
        required: true,
        placeholder: 'formDef.field.documentUrl.placeholder'
      },
      {
        key: 'intendedUse',
        label: 'formDef.field.intendedUse',
        type: 'select',
        required: true,
        options: [
          { value: 'commercial', label: 'formDef.option.commercial' },
          { value: 'non-commercial', label: 'formDef.option.nonCommercial' },
        ]
      },
      {
        key: 'reason',
        label: 'formDef.field.additionalInfo',
        type: 'textarea',
        required: false,
        rows: 4,
        placeholder: 'formDef.field.additionalInfo.placeholder'
      }
    ]
  },
  {
    name: 'formDef.obsahovaChyba.name',
    slug: 'formular-pro-nahlaseni-obsahove-chyby',
    aliases: ["Formulář pro nahlášení obsahové chyby", "Content error report form"],
    title: 'formDef.obsahovaChyba.title',
    intro: '',
    endpoint: API_ENDPOINT,
    submitLabel: 'formDef.submitDefault',
    fields: [
      ...commonFields.slice(0, 2),

      {
        key: 'documentUrl',
        label: 'formDef.field.documentUrl',
        type: 'url',
        required: true,
        placeholder: 'formDef.field.documentUrl.placeholder'
      },
      {
        key: 'reason',
        label: 'formDef.field.descContentError',
        type: 'textarea',
        required: true,
        rows: 4,
        placeholder: 'formDef.field.descContentError.placeholder'
      }
    ]
  },

]

const lookup = definitions.reduce((map, def) => {
  const identifiers = new Set([def.name, def.slug, ...def.aliases])
  identifiers.forEach(identifier => {
    const key = normalizeForLookup(identifier)
    if (key) map.set(key, def)
  })
  return map
}, new Map())

export const DEFAULT_FORM_SLUG = definitions[0].slug

export const listForms = () => definitions.map(def => ({
  name: def.name,
  slug: def.slug,
  title: def.title,
  intro: def.intro
}))

export const getFormDefinition = identifier => {
  if (!identifier) return null
  const key = normalizeForLookup(identifier)
  return lookup.get(key) || null
}

export const getDefaultForm = () => lookup.get(DEFAULT_FORM_SLUG)
