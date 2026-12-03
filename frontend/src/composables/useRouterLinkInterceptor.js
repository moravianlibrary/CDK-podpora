import { onBeforeUnmount, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'

const isModifiedEvent = (event) =>
  event.metaKey || event.altKey || event.ctrlKey || event.shiftKey

const stripBase = (path) => {
  const base = (import.meta.env.BASE_URL || '/').replace(/\/$/, '')
  return base && path.startsWith(base) ? path.slice(base.length) || '/' : path
}

const isFlowRoutePath = (path) =>
  path.startsWith('/formular') || path.startsWith('/pouziti-casti-dokumentu')

export function useRouterLinkInterceptor(targetRef) {
  const router = useRouter()

  const clickHandler = (event) => {
    if (event.defaultPrevented || event.button !== 0 || isModifiedEvent(event)) return

    const anchor = event.target?.closest?.('a')
    if (!anchor) return

    if (anchor.hasAttribute('download')) return
    const targetAttr = anchor.getAttribute('target')
    if (targetAttr && targetAttr !== '_self') return

    const hrefAttr = anchor.getAttribute('href')
    if (!hrefAttr || hrefAttr.startsWith('#')) return

    const protocolsToSkip = ['mailto:', 'tel:', 'javascript:']

    try {
      const url = new URL(anchor.href, window.location.href)
      if (protocolsToSkip.includes(url.protocol)) return
      if (url.origin !== window.location.origin) return

      const pathname = stripBase(url.pathname)
      let to = pathname + url.search + url.hash
      if (!to) return

      if (isFlowRoutePath(pathname)) {
        const params = new URLSearchParams(url.search)
        const originRoute = router.currentRoute?.value

        if (
          originRoute &&
          !params.has('from') &&
          !isFlowRoutePath(originRoute.path || '')
        ) {
          const returnTo = originRoute.fullPath || originRoute.path || '/'
          params.set('from', returnTo)
        }

        const search = params.toString()
        to = pathname + (search ? `?${search}` : '') + url.hash
      }

      event.preventDefault()
      router.push(to).catch(() => {})
    } catch {
      return
    }
  }

  const addListener = (el) => {
    if (el) el.addEventListener('click', clickHandler)
  }

  const removeListener = (el) => {
    if (el) el.removeEventListener('click', clickHandler)
  }

  onMounted(() => {
    addListener(targetRef?.value)
  })

  onBeforeUnmount(() => {
    removeListener(targetRef?.value)
  })

  watch(
    () => targetRef?.value,
    (newEl, oldEl) => {
      if (newEl === oldEl) return
      removeListener(oldEl)
      addListener(newEl)
    }
  )
}

export default useRouterLinkInterceptor
