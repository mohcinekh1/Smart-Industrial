import { defineConfig, type ViteDevServer } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The ready-to-test application is the default local workspace.
const backendPort = process.env.SIIP_BACKEND_PORT?.trim() || '8082'
if (!/^\d{4,5}$/.test(backendPort) || Number(backendPort) < 1024 || Number(backendPort) > 65535) {
  throw new Error('SIIP_BACKEND_PORT doit être un port local entre 1024 et 65535.')
}

export default defineConfig({
  cacheDir: process.env.VITE_SIIP_WORKSPACE === 'demonstration' ? 'node_modules/.vite-demonstration' : undefined,
  plugins: [react(), tailwindcss(), {
    name: 'siip-local-entry',
    configureServer(server: ViteDevServer) {
      server.middlewares.use((request, response, next) => {
        const address = server.httpServer?.address()
        const path = request.url?.startsWith('/') ? request.url : '/'
        const navigation = request.headers['sec-fetch-mode'] === 'navigate'
          || request.headers.accept?.includes('text/html') || path === '/' || path.startsWith('/connexion')
        if (typeof address === 'object' && address?.port === 5173
          && ['GET', 'HEAD'].includes(request.method ?? '') && !path.startsWith('/api/') && navigation) {
          response.writeHead(307, { Location: 'http://127.0.0.1:5174' + path, 'Cache-Control': 'no-store' })
          response.end()
          return
        }
        next()
      })
    },
  }],
  server: { proxy: { '/api': { target: `http://127.0.0.1:${backendPort}`, changeOrigin: false } } },
})
