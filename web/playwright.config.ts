import { defineConfig } from '@playwright/test'

const ADDRESS = 'http://127.0.0.1:4173'

/** The finished website in a real browser, with a small map that the tests draw themselves. */
export default defineConfig({
  testDir: 'browser',
  workers: 2,
  timeout: 60_000,
  expect: { timeout: 20_000 }, // without a graphics chip a large window takes its time
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  use: { baseURL: ADDRESS, browserName: 'chromium' },
  webServer: { command: 'npm run build && npm run preview -- --port 4173 --strictPort', url: ADDRESS },
})
