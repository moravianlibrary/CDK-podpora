import { onBeforeUnmount, onMounted, ref } from 'vue'
import { getJson } from '@/api/statusApi.js'

export function usePoll(path, intervalMs = 10000) {
  const data = ref(null)
  const error = ref(null)
  const loading = ref(true)
  let timer = null

  async function load() {
    try {
      data.value = await getJson(path)
      error.value = null
    } catch (e) {
      error.value = e
    } finally {
      loading.value = false
    }
  }

  function start() {
    stop()
    timer = setInterval(() => {
      if (!document.hidden) load()
    }, intervalMs)
  }
  function stop() {
    if (timer) clearInterval(timer)
    timer = null
  }
  function onVisible() {
    if (!document.hidden) load()
  }

  onMounted(() => {
    load()
    start()
    document.addEventListener('visibilitychange', onVisible)
  })
  onBeforeUnmount(() => {
    stop()
    document.removeEventListener('visibilitychange', onVisible)
  })

  return { data, error, loading }
}
