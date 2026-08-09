import { resolve } from 'node:path'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Serves /support without the .html extension in dev, matching how Flask serves
// it in production. Without this the same page would live at two different URLs
// depending on which server you were pointed at.
const supportRoute = {
  name: 'support-route',
  configureServer(server) {
    server.middlewares.use((req, _res, next) => {
      if (req.url === '/support' || req.url === '/support/') req.url = '/support.html'
      next()
    })
  },
}

// The frontend is a separate project, but it deploys to the same origin as the
// API: Vite builds into Flask's static folder, and `base` makes the emitted HTML
// reference the hashed assets at /static/... — the path Flask's default static
// handler already serves, so no extra route is needed.
//
// In dev, `proxy` forwards API calls from the Vite server (:5173) to Flask
// (:5000), so the browser sees a single origin there too and CORS never applies.
export default defineConfig(({ command }) => ({
  plugins: [vue(), supportRoute],
  // Only the build needs the /static/ prefix. Applying it in dev too would move
  // the dev server to localhost:5173/static/ for no benefit.
  base: command === 'build' ? '/static/' : '/',
  build: {
    outDir: '../static',
    emptyOutDir: true,
    // Swagger UI is ~1.4MB on its own. That's expected and contained to the
    // reference page, so the generic "chunk is large" warning is just noise.
    chunkSizeWarningLimit: 1600,
    // Two entry points, each named for the path it is served from: the API
    // reference at / and the support chat at /support. Keeping them separate
    // means chat visitors never download Swagger UI.
    rollupOptions: {
      input: {
        docs: resolve(import.meta.dirname, 'index.html'),
        support: resolve(import.meta.dirname, 'support.html'),
      },
    },
  },
  server: {
    proxy: {
      '/ask': 'http://localhost:5000',
      '/health': 'http://localhost:5000',
      '/openapi.yaml': 'http://localhost:5000', // so the reference page resolves the spec in dev
    },
  },
}))
