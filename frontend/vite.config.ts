import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  plugins: [react()],
  // strictPort: fail loudly instead of silently moving to another port when 5173 is busy (e.g. a stale dev server
  // left running from a previous session) -- the backend's CORS allowlist only names 5173/127.0.0.1:5173.
  server: {strictPort: true, proxy: {'/api': process.env.RLADPATH_API_URL ?? 'http://127.0.0.1:8000'}},
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [{name: 'graph-layout', test: /cose-base|layout-base|cytoscape-fcose/}],
        },
      },
    },
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
})
