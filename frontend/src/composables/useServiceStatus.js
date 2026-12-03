import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getJson } from '@/api/statusApi.js'

const data = ref(null)
const error = ref(null)
const loading = ref(true)
let subscribers = 0
let timer = null

async function load() {
  try {
    data.value = await getJson('/client/summary')
    error.value = null
  } catch (e) {
    error.value = e
  } finally {
    loading.value = false
  }
}

const onVisible = () => {
  if (!document.hidden) load()
}

function start() {
  load()
  timer = setInterval(() => {
    if (!document.hidden) load()
  }, 10000)
  document.addEventListener('visibilitychange', onVisible)
}

function stop() {
  clearInterval(timer)
  timer = null
  document.removeEventListener('visibilitychange', onVisible)
}

export function useServiceStatus() {
  onMounted(() => {
    if (subscribers++ === 0) start()
  })
  onBeforeUnmount(() => {
    if (--subscribers === 0) stop()
  })

  const libraries = computed(() => data.value?.libraries ?? [])
  const shell = computed(() => data.value?.shell ?? null)
  const byId = computed(() => Object.fromEntries(libraries.value.map((lib) => [lib.id, lib])))
  const troubled = computed(() =>
    libraries.value.filter((lib) => lib.monitoringActive !== false && lib.status !== 'OK' && lib.status !== 'UNKNOWN'),
  )

  return {
    data,
    error,
    loading,
    libraries,
    shell,
    troubled,
    libraryStatus: (code) => byId.value[String(code || '').toLowerCase()] || null,
  }
}
