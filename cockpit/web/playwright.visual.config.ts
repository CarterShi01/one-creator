import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

/**
 * Visual snapshots are intentionally excluded from the fast default suite, but they
 * still need a real entrypoint. Inheriting the base config keeps browser, fixture
 * server, viewport tolerance, and offline determinism identical to layout e2e.
 */
export default defineConfig(base, {
  testIgnore: ["authenticated-nonfounder.spec.ts", "member.spec.ts"],
  testMatch: "visual.spec.ts",
});
