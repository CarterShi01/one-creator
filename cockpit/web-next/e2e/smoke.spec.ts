import { expect, test } from "@playwright/test";
import { mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
});

test("M1 probe verifies bundle, API, principal and Legacy isolation", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });

  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1, name: "新座舱已经独立点亮。" })).toBeVisible();
  await expect(page.getByText("已连接 · OC App facade")).toBeVisible();
  await expect(page.getByText("founder:e2e")).toBeVisible();
  await expect(page.getByText("通过", { exact: true })).toHaveCount(5);
  await expect(page.getByRole("link", { name: /打开现有 Cockpit/ })).toHaveAttribute(
    "href",
    "https://oc.enjoyapier.cloud",
  );
  await expect(page.getByRole("link", { name: "查看 M3 界面骨架" })).toHaveAttribute("href", "/milestones/m3");
  expect(consoleErrors).toEqual([]);
});

test("M3 milestone preview is publicly navigable and responsive", async ({ page }) => {
  await page.goto("/milestones/m3");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByText("状态定义不是知识点，是当前训练瓶颈。")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("SPA fallback and query survive a direct non-root URL", async ({ page }) => {
  await page.goto("/non-existent-spa-route?x=1");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("新座舱已经独立点亮。");
  await expect(page).toHaveURL(/\/non-existent-spa-route\?x=1$/);
});

test("390px layout remains usable and keyboard focus is visible", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("main")).toBeVisible();

  const legacy = page.getByRole("link", { name: /打开现有 Cockpit/ });
  const box = await legacy.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.height).toBeGreaterThanOrEqual(44);

  await page.keyboard.press("Tab");
  const focused = page.locator(":focus-visible");
  await expect(focused).toHaveCount(1);
  expect(await focused.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe("none");
});
