import { onBeforeUnmount, ref, toValue, watchEffect } from 'vue'

export const pageTitle = ref('')

let owner = null

export function usePageTitle(source) {
  const id = Symbol('page')
  owner = id
  watchEffect(() => {
    if (owner === id) pageTitle.value = toValue(source) || ''
  })
  onBeforeUnmount(() => {
    if (owner !== id) return
    owner = null
    pageTitle.value = ''
  })
}
