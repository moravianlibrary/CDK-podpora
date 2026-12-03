import { computed, ref } from 'vue'
import config from '@/config.js'
import { fetchCdkUser, hasDnntAccess, isAdmin } from '@/api/cdk.js'

const user = ref(null)
const userLoaded = ref(false)
let userPromise = null

export function useCdkUser() {
  if (!userPromise) {
    userPromise = fetchCdkUser().then((value) => {
      user.value = value
      userLoaded.value = true
    })
  }
  return {
    user,
    userLoaded,
    loggedIn: computed(() => Boolean(user.value)),
    dnntAccess: computed(() => hasDnntAccess(user.value)),
    isAdmin: computed(() => isAdmin(user.value)),
    loginUrl: `${config.cdkClientUrl}/`,
  }
}
