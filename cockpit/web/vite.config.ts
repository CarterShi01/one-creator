import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': `${import.meta.dirname}/src`,
    },
  },
  server: {
    // during development, proxies /api to the local panel service.
    // Production is same-origin behind nginx and never goes through this.
    proxy: {
      '/api': {
        target: process.env.OC_API_ORIGIN ?? 'http://localhost:8787',
        changeOrigin: false,
      },
    },
  },
})
