"use strict";
const { defineConfig } = require("@playwright/test");
const path = require("node:path");
const frontend = path.resolve(__dirname, "..", "cockpit", "desktop");
const port = 5319;
module.exports = defineConfig({
  testDir: "./ui-tests", testMatch: "full-workspace.spec.ts",
  timeout: 90000, workers: 1, retries: 0, reporter: "list",
  outputDir: "workspace-test-results",
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: `"${process.execPath}" "${path.join(frontend, "node_modules", "vite", "bin", "vite.js")}" --host 127.0.0.1 --port ${port} --strictPort`,
    cwd: frontend, url: `http://127.0.0.1:${port}`, reuseExistingServer: false, timeout: 120000,
    env: { OC_NEXT_PLAYWRIGHT_PORT: String(port),
      OC_VITE_CACHE_DIR: path.join(frontend, "node_modules", ".vite-native-workspace"),
      VITE_APP_CHANNEL: "next-test", VITE_BUILD_REVISION: "desktop-full-workspace-fixture",
      VITE_APP_VERSION: "0.4.1", VITE_OMNIGENT_WORKBENCH_URL: "https://runtime.example.test/",
      VITE_OMNIGENT_SSO_ENABLED: "0" },
  },
});
