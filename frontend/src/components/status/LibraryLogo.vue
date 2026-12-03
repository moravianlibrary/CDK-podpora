<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  id: { type: String, required: true },
  name: { type: String, default: '' },
  logoUrl: { type: String, default: null },
  logoText: { type: String, default: '' },
  size: { type: Number, default: 40 },
})

const failed = ref(false)
const loaded = ref(false)
watch(() => props.logoUrl, () => { failed.value = false; loaded.value = false })

const initials = computed(() => {
  if (props.logoText) return props.logoText
  const words = (props.name || props.id).split(/\s+/).filter(Boolean)
  if (words.length === 0) return '?'
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase()
  return (words[0][0] + words[1][0]).toUpperCase()
})

const tint = computed(() => {
  let hash = 0
  for (const ch of props.id) hash = (hash * 31 + ch.charCodeAt(0)) % 360
  return `hsl(${hash}, 35%, 90%)`
})
</script>

<template>
  <div class="logo-box" :style="{ '--logo-size': size + 'px' }">
    <img
      v-if="logoUrl && !failed"
      v-show="loaded"
      :src="logoUrl"
      :alt="name || id"
      @load="loaded = true"
      @error="failed = true"
    />
    <span v-if="!logoUrl || failed || !loaded" class="monogram" :style="{ background: tint }" :aria-label="name || id">
      {{ initials }}
    </span>
  </div>
</template>

<style scoped>
.logo-box {
  width: var(--logo-size);
  height: var(--logo-size);
  flex: 0 0 auto;
  display: grid;
  place-items: center;
}
.logo-box img {
  max-width: 100%;
  max-height: 100%;
  width: auto;
  height: auto;
  object-fit: contain;
}
.monogram {
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  border-radius: var(--r-md);
  font-family: var(--font-display);
  font-weight: 600;
  font-size: calc(var(--logo-size) * 0.38);
  color: var(--ink-strong);
}
</style>
