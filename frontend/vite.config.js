import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/upload": "http://localhost:8000",
      "/process": "http://localhost:8000",
      "/group": "http://localhost:8000",
      "/dummy": "http://localhost:8000",
      "/generate": "http://localhost:8000",
      "/files": "http://localhost:8000",
      "/preview": "http://localhost:8000",
      "/download-zip": "http://localhost:8000",
    },
  },
})
