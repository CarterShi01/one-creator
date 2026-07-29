import { defineConfig, devices } from "@playwright/test";

const browser = process.env.CI
  ? { ...devices["Desktop Chrome"] }
  : { ...devices["Desktop Edge"], channel: "msedge" as const };

export default defineConfig({
  testDir: "./e2e",
  testMatch: "partner.spec.ts",
  fullyParallel: false,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5408",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: process.env.CI ? "chromium" : "edge", use: browser }],
  expect: {
    toHaveScreenshot: { maxDiffPixelRatio: 0.002 },
  },
  webServer: [
    {
      command: "node e2e/mock-partner-brain.mjs",
      url: "http://127.0.0.1:5412/health",
      reuseExistingServer: false,
      env: { OC_MOCK_BRAIN_PORT: "5412" },
    },
    {
      command: "npm --prefix ../panel run build && node ../panel/dist/panel/src/server.js",
      url: "http://127.0.0.1:5410/api/health",
      reuseExistingServer: false,
      env: {
        OC_PANEL_PORT: "5410",
        OC_BRAIN_URL: "http://127.0.0.1:5412",
        OC_PARTNER_USERS: JSON.stringify([
          { id: "alice", password: "partner-test-password", projects: ["shared-public", "listed-private"] },
        ]),
        OC_SESSION_SECRET: "partner-e2e-session-secret",
        OC_COOKIE_SECURE: "0",
        OC_LLM_BASE_URL: "http://127.0.0.1:5412/v1",
        OC_LLM_API_KEY: "partner-e2e-key",
        OC_LLM_MODEL: "stub",
      },
    },
    {
  command: "npm run dev:vite -- --port 5408 --strictPort --host 127.0.0.1",
      url: "http://127.0.0.1:5408",
      reuseExistingServer: false,
      env: { VITE_OC_OFFLINE: "0", OC_API_ORIGIN: "http://127.0.0.1:5410" },
    },
  ],
});