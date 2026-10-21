import { defineConfig, devices } from "@playwright/test";

const port = Number.parseInt(process.env.OC_NEXT_PLAYWRIGHT_PORT ?? "5299", 10);

export default defineConfig({
  testDir: "./ui-contract",
  fullyParallel: true,
  // A contract may cross two cold Vite document loads on the shared build
  // host. Keep assertion and explicit interaction SLAs strict while giving
  // the complete test lifecycle enough time to reach those assertions.
  timeout: 60_000,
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
    timeout: 60_000,
    env: {
      VITE_APP_CHANNEL: "next-test",
      VITE_BUILD_REVISION: "ui-contract-revision",
      VITE_APP_VERSION: "v2.3.0",
      VITE_OMNIGENT_WORKBENCH_URL: "https://runtime.example.test/",
      VITE_OMNIGENT_SSO_ENABLED: "0",
    },
  },
});
