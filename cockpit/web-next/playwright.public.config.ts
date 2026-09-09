import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.OC_NEXT_PUBLIC_BASE_URL ?? "https://oc-next.enjoyapier.cloud";

export default defineConfig({
  testDir: "./ui-contract",
  testMatch: "public-release.spec.ts",
  fullyParallel: false,
  retries: 0,
  reporter: "list",
  use: { baseURL, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "firefox-desktop", use: { ...devices["Desktop Firefox"] } },
    { name: "firefox-mobile-web", use: { ...devices["Desktop Firefox"], viewport: { width: 390, height: 844 }, isMobile: false } },
  ],
});
