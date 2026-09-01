import type { Page } from "@playwright/test";

export async function mockProbeApi(page: Page) {
  await page.route("**/api/health", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ ok: true, facade: "OC App test facade" }),
  }));
  await page.route("**/api/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({
      login_required: true,
      authed: true,
      user: "founder",
      principal: { kind: "founder", id: "e2e" },
    }),
  }));
}
