import { defineConfig, devices } from "@playwright/test";

const port = 5311;
export default defineConfig({
  testDir: "./ui-contract", testMatch: "mobile-pwa.spec.ts", workers: 1, timeout: 120_000,
  expect: { timeout: 15_000 }, reporter: "list",
  use: { baseURL: `http://127.0.0.1:${port}`, ...devices["iPhone 13"], browserName: "chromium", trace: "retain-on-failure" },
  webServer: { command: `npm run preview -- --port ${port} --strictPort`, url: `http://127.0.0.1:${port}`, reuseExistingServer: false, timeout: 120_000 },
});
