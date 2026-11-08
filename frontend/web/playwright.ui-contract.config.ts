import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const port = Number.parseInt(process.env.OC_NEXT_PLAYWRIGHT_PORT ?? "5299", 10);

export default defineConfig({
  testDir: "./ui-contract",
  fullyParallel: true,
  // A contract may cross several cold Vite document loads on the shared build
  // host. Assertions still fail independently; the lifecycle budget must not
  // expire first and hide which business contract actually failed.
  timeout: 120_000,
  expect: { timeout: 15_000 },
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npm run dev -- --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      // Concurrent native/browser fixture servers must not replace each other's prebundles.
      OC_VITE_CACHE_DIR: resolve("node_modules", `.vite-ui-contract-${port}`),
      VITE_APP_CHANNEL: "next-test",
      VITE_BUILD_REVISION: "ui-contract-revision",
      VITE_APP_VERSION: "v2.3.0",
      VITE_OMNIGENT_WORKBENCH_URL: "https://runtime.example.test/",
      VITE_OMNIGENT_SSO_ENABLED: "0",
    },
  },
});
