import { defineConfig, devices } from "@playwright/test";
import { fileURLToPath } from "node:url";

const webPort = Number.parseInt(process.env.OC_SYSTEM_E2E_WEB_PORT ?? "5394", 10);
// The contract webServer builds Panel and Web, seeds a fresh authority set,
// and boots Prefect plus the OC processes before exposing the health URL.
// Keep this infrastructure budget separate from all Journey assertion limits.
const startupTimeout = Number.parseInt(process.env.OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS ?? "600000", 10);
const mode = process.env.OC_E2E_MODE ?? "contract";
const browserName = process.env.OC_E2E_BROWSER ?? "chromium";
const browserExecutable = process.env.OC_E2E_BROWSER_EXECUTABLE?.trim();
const outputDir = fileURLToPath(new URL("../../output/playwright/system/test-results", import.meta.url));

if (mode !== "contract" && mode !== "full") {
  throw new Error(`OC_E2E_MODE must be contract or full, received ${mode}`);
}
if (!Number.isSafeInteger(startupTimeout) || startupTimeout < 120_000 || startupTimeout > 600_000) {
  throw new Error("OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS must be an integer between 120000 and 600000");
}
if (browserName !== "chromium" && browserName !== "firefox") {
  throw new Error(`OC_E2E_BROWSER must be chromium or firefox, received ${browserName}`);
}
if (mode === "full" && !process.env.OC_E2E_COCKPIT_ORIGIN) {
  throw new Error("full mode requires OC_E2E_COCKPIT_ORIGIN");
}
if (mode === "full" && !process.env.OC_E2E_SESSION_TOKEN
    && (!process.env.OC_E2E_USER || !process.env.OC_E2E_PASSWORD)) {
  throw new Error("full mode requires OC_E2E_SESSION_TOKEN or OC_E2E_USER plus OC_E2E_PASSWORD");
}
if (mode === "full" && !process.env.OC_E2E_PROJECT) {
  throw new Error("full mode requires OC_E2E_PROJECT");
}

export default defineConfig({
  testDir: "./e2e-system",
  globalTeardown: "./e2e-system/global-teardown.ts",
  outputDir,
  // Journeys exercise several real services and durable writes. Keep their
  // lifecycle budget above the sum of those steps; individual assertions and
  // request waits remain bounded independently below.
  timeout: 600_000,
  expect: { timeout: 90_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  grep: process.env.OC_E2E_GREP ? new RegExp(process.env.OC_E2E_GREP) : undefined,
  reporter: process.env.CI
    ? [["github"], ["html", { outputFolder: "../../output/playwright/system/report", open: "never" }]]
    : [["list"], ["html", { outputFolder: "../../output/playwright/system/report", open: "never" }]],
  use: {
    baseURL: mode === "full"
      ? process.env.OC_E2E_COCKPIT_ORIGIN
      : `http://127.0.0.1:${webPort}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    actionTimeout: 60_000,
    navigationTimeout: 180_000,
  },
  projects: [{
    name: `cockpit-next-${browserName}`,
    use: {
      ...(browserName === "firefox" ? devices["Desktop Firefox"] : devices["Desktop Chrome"]),
      browserName,
      ...(browserExecutable ? { launchOptions: { executablePath: browserExecutable } } : {}),
    },
  }],
  webServer: mode === "contract" ? {
    command: "node ../../e2e/system/stack.mjs",
    url: `http://127.0.0.1:${webPort}`,
    reuseExistingServer: process.env.OC_SYSTEM_E2E_REUSE_SERVER === "1",
    timeout: startupTimeout,
    env: {
      OC_SYSTEM_E2E_PROVIDER_PORT: process.env.OC_SYSTEM_E2E_PROVIDER_PORT ?? "5391",
      OC_SYSTEM_E2E_APP_PORT: process.env.OC_SYSTEM_E2E_APP_PORT ?? "5392",
      OC_SYSTEM_E2E_PANEL_PORT: process.env.OC_SYSTEM_E2E_PANEL_PORT ?? "5393",
      OC_SYSTEM_E2E_WEB_PORT: String(webPort),
      OC_SYSTEM_E2E_PREFECT_PORT: process.env.OC_SYSTEM_E2E_PREFECT_PORT ?? "5395",
      OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS: String(startupTimeout),
      OC_SYSTEM_E2E_AUTOMATION_CONCURRENCY: process.env.OC_SYSTEM_E2E_AUTOMATION_CONCURRENCY ?? "4",
    },
  } : undefined,
});
