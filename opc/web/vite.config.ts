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
    // 开发期把 /api 转给本机面板服务(opc/api)。生产是同机 nginx 同源,不走这里。
    proxy: {
      '/api': {
        target: process.env.OC_API_ORIGIN ?? 'http://localhost:8787',
        changeOrigin: false,
      },
    },
  },
})
