const { defineConfig } = require("@playwright/test");

module.exports = defineConfig({
  testDir: "./ui-tests",
  testIgnore: "**/full-workspace.spec.ts",
  timeout: 60000,
  workers: 1,
  retries: 0,
  reporter: "list",
  outputDir: "test-results",
});
