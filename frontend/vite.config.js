import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development the frontend calls /api/* and Vite proxies it to the Django server.
// In production set VITE_API_BASE_URL (e.g. https://your-backend.onrender.com/api).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_PROXY_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
