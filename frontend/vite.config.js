import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const base = process.env.VITE_BASE_PATH || '/'
const prefix = base.replace(/\/$/, '')

export default defineConfig({
  base,
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.js'],
  },
  server: {
    proxy: {
      [`${prefix}/api/forms`]: {
        target: process.env.FORMS_API_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(new RegExp(`^${prefix}/api/forms`), ''),
      },
      [`${prefix}/api/status`]: {
        target: process.env.STATUS_API_TARGET || 'http://127.0.0.1:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(new RegExp(`^${prefix}/api/status`), '/api'),
      },
    },
  },
})
