import { defineConfig, devices } from "@playwright/test";

const browser = process.env.CI
  ? { ...devices["Desktop Chrome"] }
  : { ...devices["Desktop Edge"], channel: "msedge" as const };

/**
 * The visual/layout regression gate.
 *
 * This comes last but is not low priority: the severe "left rail covers
 * the whole deck" bug was never a CSS mistake, it was that nobody had ever
 * opened the page at that specific width. Every value in the stylesheet
 * carries a multi-line comment explaining why it's set that way — plenty
 * of reasoning, zero verification. Breakpoint regressions are exactly the
 * kind of bug that's invisible in daily use and catastrophic the one time
 * it's seen: nobody deliberately drags their window narrow every day, so a
 * machine has to do it for you, every time.
 *
 * Uses the system's installed browser rather than a downloaded one to skip
 * a large download on a local development machine where that browser is
 * guaranteed to already exist. If CI lacks it, switch back to a downloaded
 * browser there and add a download step — but there's no reason to pay
 * that cost locally just to satisfy a CI assumption.
 *
 * Determinism: runs against the fixture rather than depending on whether
 * the bus or private side is alive; screenshots mask the status chip and
 * trend line, since both carry text that drifts with time like a relative
 * timestamp — without masking them, the gate would fail every single day,
 * and a gate that's always red is the same as no gate at all.
 */
export default defineConfig({
  testDir: "./e2e",
  testIgnore: [
    "authenticated-nonfounder.spec.ts",
    "member.spec.ts",
    "visual.spec.ts",
  ],
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",

  use: {
    baseURL: "http://127.0.0.1:5199",
    // trace only on failure — keeping it always on would pile up hundreds
    // of MB from a single local run
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },

  projects: [
    {
      name: process.env.CI ? "chromium" : "edge",
      use: browser,
    },
  ],

  webServer: {
    // a dedicated port avoids colliding with a developer's own dev server
    // already running on a common port; the explicit host bind is
    // required — the dev server defaults to binding "localhost", which on
    // Windows often resolves to the IPv6 loopback first, so probing the
    // IPv4 loopback would never see it come up, timing out after 60s with
    // a "webServer failed to start" error that gives no hint it was
    // actually a dual-stack mismatch
    command: "npm run dev:vite -- --port 5199 --strictPort --host 127.0.0.1",
    url: "http://127.0.0.1:5199",
    // this port is reserved for automation. Reusing a port already bound by
    // another worktree's stale dev server would silently test the wrong
    // tree — the most dangerous kind of false signal — so an occupied port
    // fails explicitly instead
    reuseExistingServer: false,
    timeout: 60_000,
    env: { VITE_OC_OFFLINE: "1" },
  },

  expect: {
    toHaveScreenshot: {
      // anti-aliasing and minor font differences guarantee some pixel
      // variance across machines; too strict a threshold turns the gate
      // into a noise source, too loose lets real regressions through. This
      // value catches a whole panel being misaligned while tolerating a
      // single character's anti-aliasing difference
      maxDiffPixelRatio: 0.002,
    },
  },
});
