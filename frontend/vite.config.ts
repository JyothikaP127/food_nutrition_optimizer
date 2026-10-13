/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // Where the dev server forwards /api requests. Only used by `npm run dev`;
  // production builds talk to the API through VITE_API_BASE_URL or a reverse proxy.
  const proxyTarget = env.VITE_DEV_PROXY_TARGET || 'http://localhost:8000'

  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
    // Vitest: component tests run in jsdom against mocked API responses (no network, no real data).
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      css: false,
      restoreMocks: true,
      // jsdom page tests take 1-4 s each on a busy machine; Vitest's 5 s default made them time out intermittently.
      // This only bounds how long a stuck test may take to fail; the assertions are unchanged.
      testTimeout: 20_000,
    },
  }
})
