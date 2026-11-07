import { expect, test } from "@playwright/test";
import { mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web-next/ui-contract/fixtures";

test("standalone client without a URL hint keeps Desktop composition and canonical reload", async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  const notifications: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/notifications/")) notifications.push(request.url());
  });
  await page.goto("/");
  await expect(page.locator('meta[name="oc-frontend-surface"]')).toHaveAttribute("content", "desktop");
  await expect(page.locator('[data-workspace-shell="desktop"]')).toBeVisible();
  await expect(page).toHaveURL(/\/cockpit\?surface=desktop$/);
  await expect(page.locator(".oc-system-top-bar, .oc-next-mobile-nav, .oc-m6-notification-setup")).toHaveCount(0);
  await page.reload();
  await expect(page.locator('[data-workspace-shell="desktop"]')).toBeVisible();
  await expect(page).toHaveURL(/\/cockpit\?surface=desktop$/);
  expect(notifications).toEqual([]);
});

test("standalone unauthenticated entry preserves the canonical same-OC login return", async ({ page }) => {
  await page.route("**/api/me", (route) => route.fulfill({ json: { login_required: true, authed: false, principal: null } }));
  await page.goto("/cockpit?v=agent&auth_error=sign_in_expired");
  await expect(page.locator('meta[name="oc-frontend-surface"]')).toHaveAttribute("content", "desktop");
  await expect(page.locator(".oc-admission-gate")).toBeVisible();
  const href = await page.getByRole("link", { name: "继续登录" }).getAttribute("href");
  const url = new URL(href!, page.url());
  expect(url.origin).toBe(new URL(page.url()).origin);
  expect(url.pathname).toBe("/api/auth/start");
  expect(url.searchParams.get("return_to")).toBe("/cockpit?v=agent&surface=desktop");
  await expect(page.locator('[data-workspace-shell="desktop"], iframe')).toHaveCount(0);
});
