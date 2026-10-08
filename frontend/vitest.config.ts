import { defineConfig } from 'vitest/config'

// Separado de vite.config.ts: ningun tsconfig lo incluye, asi que no toca tsc -b
// ni el build. Ver docs/e75/b2_cobertura_frontend.md.
export default defineConfig({
  // Sin .env: frontend/.env local trae una VITE_SCORING_ADMIN_KEY real y los
  // tests darian distinto en local y en CI.
  envDir: false,
  test: {
    environment: 'jsdom',
    env: { VITE_API_URL: 'http://api.test/', VITE_SCORING_ADMIN_KEY: '' },
    restoreMocks: true,
    unstubGlobals: true,
    unstubEnvs: true,
    coverage: {
      provider: 'v8',
      include: ['src/lib/**', 'src/api/**'],
      reporter: ['text', 'json-summary', 'html'],
      thresholds: { lines: 85 },
    },
  },
})
