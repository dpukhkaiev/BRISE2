import { defineConfig, devices } from '@playwright/test'

// Browser tests of the built app (e2e/). The backend is faked in the test (e2e/support), so no broker is needed.
const PORT = 4173

export default defineConfig({
  testDir: 'e2e',
  tsconfig: './tsconfig.e2e.json',
  // a flaky test must show as failing, not pass on a retry
  retries: 0,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: 'retain-on-failure'
  },
  projects: [
    // Playwright's bundled Chromium everywhere; its default viewport (1280x720) is wider than the tabs' 960 px
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } }
  ],
  webServer: {
    command: `npm run build && npx vite preview --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 180_000
  }
})
