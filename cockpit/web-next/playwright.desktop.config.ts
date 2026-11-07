import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const port = Number.parseInt(process.env.OC_DESKTOP_PLAYWRIGHT_PORT ?? "5319", 10);

export default defineConfig({
  testDir: "./ui-contract",
  testMatch: "desktop-workspace.spec.ts",
  grepInvert: /(?:browser|Mobile Next) Messages retains browser Push enrollment/,
  fullyParallel: true,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: `http://127.0.0.1:${port}`, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [{ name: "standalone-desktop", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npm --prefix ../desktop run dev -- --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      OC_VITE_CACHE_DIR: resolve("../desktop/node_modules", `.vite-ui-contract-${port}`),
      VITE_APP_CHANNEL: "next-test",
      VITE_BUILD_REVISION: "ui-contract-revision",
      VITE_APP_VERSION: "v2.3.0",
      VITE_OMNIGENT_WORKBENCH_URL: "https://runtime.example.test/",
      VITE_OMNIGENT_SSO_ENABLED: "0",
    },
  },
});
