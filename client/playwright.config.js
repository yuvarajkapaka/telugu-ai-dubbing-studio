import { defineConfig, devices } from "@playwright/test";

// Smoke tests run the real UI against a mocked API (see e2e/), so they need no
// GPU or backend. Start: `npm run test:e2e`.
export default defineConfig({
  testDir: "./e2e",
  // The first page load waits for Vite to pre-bundle dependencies.
  timeout: 90_000,
  expect: { timeout: 10_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://127.0.0.1:4173",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 4173 --strictPort",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: !process.env.CI,
    env: { VITE_API_URL: "http://api.test" },
  },
});
