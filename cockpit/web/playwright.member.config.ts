import { defineConfig, devices } from "@playwright/test";

/**
 * The end-to-end config for a user-table-backed member.
 *
 * The one key difference from the sibling non-founder e2e config: this
 * one never configures the env-based user list. Deliberate — it proves
 * the new path (login asking the private side, authorized projects
 * sourced from the declaration layer's members field) does not depend on
 * that env copy. If the env-based path were ever removed entirely, this
 * config would still pass; if someone accidentally made the new path read
 * from env instead, this config would fail immediately.
 *
 * Uses its own set of ports so both e2e suites can run side by side
 * without fighting over ports.
 */
const useSystemEdge = !process.env.CI && process.platform === "win32";
const browser = useSystemEdge
  ? { ...devices["Desktop Edge"], channel: "msedge" as const }
  : { ...devices["Desktop Chrome"] };

export default defineConfig({
  testDir: "./e2e",
  testMatch: "member.spec.ts",
  fullyParallel: false,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5418",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: useSystemEdge ? "edge" : "chromium", use: browser }],
  webServer: [
    {
      command: "node e2e/mock-partner-brain.mjs",
      url: "http://127.0.0.1:5422/health",
      reuseExistingServer: false,
      env: { OC_MOCK_BRAIN_PORT: "5422" },
    },
    {
      command: "npm --prefix ../panel run build && node ../panel/dist/panel/src/server.js",
      url: "http://127.0.0.1:5420/api/health",
      reuseExistingServer: false,
      env: {
        OC_PANEL_PORT: "5420",
        OC_BRAIN_URL: "http://127.0.0.1:5422",
        // deliberately does not configure the env-based user list — see the
        // module docstring. Still configures a founder password, though, or
        // login would be disabled entirely, and what's actually being
        // tested is login enabled but going through the user-table path
        OC_LOGIN_USER: "founder",
        OC_LOGIN_PASSWORD: "founder-e2e-password",
        OC_SESSION_SECRET: "member-e2e-session-secret",
        OC_COOKIE_SECURE: "0",
        OC_PANEL_PUBLIC_URL: "http://127.0.0.1:5420",
      },
    },
    {
      command: "npm run dev:vite -- --port 5418 --strictPort --host 127.0.0.1",
      url: "http://127.0.0.1:5418",
      reuseExistingServer: false,
      env: { VITE_OC_OFFLINE: "0", OC_API_ORIGIN: "http://127.0.0.1:5420" },
    },
  ],
});
