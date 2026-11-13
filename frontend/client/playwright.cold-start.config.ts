import { defineConfig, devices } from "@playwright/test";

const port = Number.parseInt(process.env.OC_DESKTOP_COLD_PORT ?? "5310", 10);

export default defineConfig({
  testDir: "./ui-contract",
  testMatch: "cold-start.spec.ts",
  fullyParallel: true,
  timeout: 30_000,
  reporter: "list",
  use: { baseURL: `http://127.0.0.1:${port}` },
  projects: [{ name: "cold-start-production", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npm run preview -- --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
