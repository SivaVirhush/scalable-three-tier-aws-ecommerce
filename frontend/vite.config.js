import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ command, mode }) => {
  const { VITE_API_URL } = loadEnv(mode, process.cwd(), 'VITE_')
  if (command === 'build' && mode !== 'development' && VITE_API_URL && VITE_API_URL !== '/api/v1') {
    let url
    try {
      url = new URL(VITE_API_URL)
    } catch {
      // Use the same configuration message for malformed URLs.
    }
    if (url?.protocol !== 'https:' || url.pathname !== '/api/v1' || url.username || url.password || url.search || url.hash) {
      throw new Error('Set VITE_API_URL to /api/v1 or an HTTPS API URL ending in /api/v1.')
    }
  }

  return { plugins: [react(), tailwindcss()], server: { strictPort: true } }
})
