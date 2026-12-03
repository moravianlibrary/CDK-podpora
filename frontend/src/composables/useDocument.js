import { computed, reactive, ref, watch } from 'vue'
import config from '@/config.js'
import { documentIdFromReferrer, resolveDocument } from '@/api/cdk.js'

const STORAGE_KEY = 'podpora-document-link'

const readSession = () => {
  try {
    return sessionStorage.getItem(STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

const initialLink = () => {
  const fromReferrer = documentIdFromReferrer()
  if (fromReferrer) return `${config.cdkClientUrl}/view/${fromReferrer}`
  return readSession()
}

const link = ref(initialLink())
const doc = reactive({ loading: false, error: false, data: null })
let controller = null
let timer = null

async function lookup(value) {
  controller?.abort()
  if (!value.trim()) {
    Object.assign(doc, { loading: false, error: false, data: null })
    return
  }
  controller = new AbortController()
  doc.loading = true
  doc.error = false
  try {
    doc.data = await resolveDocument(value, { signal: controller.signal })
    doc.loading = false
  } catch (error) {
    if (error?.name === 'AbortError') return
    doc.data = null
    doc.error = true
    doc.loading = false
  }
}

watch(link, (value) => {
  try {
    sessionStorage.setItem(STORAGE_KEY, value)
  } catch {
    return
  }
}, { flush: 'post' })

watch(link, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => lookup(value), 350)
}, { immediate: true })

export function useDocument() {
  const current = computed(() => (doc.data?.found ? doc.data : null))
  return {
    link,
    state: doc,
    document: current,
    notFound: computed(() => Boolean(doc.data && !doc.data.found)),
  }
}
