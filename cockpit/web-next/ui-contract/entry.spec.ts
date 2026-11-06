import { expect, test } from "@playwright/test";
import { mockHomeApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
});

test("browser account admission is deliberate and never blocks downloading OC", async ({ page }) => {
  await page.route("**/api/home", (route) => route.fulfill({
    status: 401, json: { login_url: "/api/auth/start?return_to=%2Faccount" },
  }));
  const authRequests: string[] = [];
  page.on("request", (request) => { if (request.url().includes("/api/auth/start")) authRequests.push(request.url()); });
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Your account. Your OC." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download OC" })).toHaveAttribute("href", "/#downloads");
  await expect(page.getByRole("link", { name: "Continue securely" })).toHaveAttribute("href", "/api/auth/start?return_to=%2Faccount");
  expect(authRequests).toEqual([]);
});

test("an expired embedded Account session returns to native browser sign-in, not an embedded password form", async ({ page }) => {
  await page.route("**/api/home", (route) => route.fulfill({
    status: 401, json: { login_url: "/api/auth/start?return_to=%2Faccount" },
  }));
  await page.goto("/account?surface=desktop");
  await expect(page.getByRole("heading", { name: "Sign in from your OC app." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Return to OC app" })).toHaveAttribute("href", "contextoctopus://account");
  await expect(page.locator('a[href^="/api/auth/start"]')).toHaveCount(0);
  await expect(page.locator('input[type="password"]')).toHaveCount(0);
});

test("Account outage surfaces recovery without claiming the private OC is offline", async ({ page }) => {
  await page.route("**/api/home", (route) => route.fulfill({ status: 503, json: { error: "unavailable" } }));
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Account settings could not be reached." })).toBeVisible();
  await expect(page.getByText("Your private Workspace remains independent of this account connection.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("catalog failure does not hide private Workspace access or offer inert component controls", async ({ page }) => {
  await page.route("**/api/home/catalog", (route) => route.fulfill({ status: 503, json: {} }));
  await page.goto("/account");
  await expect(page.getByRole("alert")).toContainText("Plan and component settings could not be loaded.");
  await expect(page.getByRole("button", { name: "Manage components" })).toBeDisabled();
  await expect(page.getByRole("link", { name: "Open Workspace", exact: true })).toHaveAttribute("href", "/api/home/cockpits/private-beijing-01/open");
  await page.unroute("**/api/home/catalog");
  await mockHomeApi(page);
  await page.getByRole("button", { name: "Retry settings" }).click();
  await expect(page.getByRole("button", { name: "Manage components" })).toBeEnabled();
});

for (const viewport of [{ width: 1440, height: 960 }, { width: 390, height: 844 }]) {
  test(`Account settings fit ${viewport.width}px and keep visible native/download exits`, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    await page.goto("/account");
    await expect(page.getByRole("heading", { name: "Account & settings" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await expect(page.getByRole("link", { name: "Open in OC app" })).toBeVisible();
    await page.screenshot({ path: info.outputPath(`account-${viewport.width}.png`), fullPage: true });
  });
}
