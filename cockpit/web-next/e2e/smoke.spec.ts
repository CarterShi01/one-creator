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

  await page.goto("/milestones/m1");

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

test("M4 shell exposes all six destinations and preserves browser history", async ({ page }) => {
  await page.goto("/");
  const global = page.getByRole("navigation", { name: "全局导航" });
  for (const label of ["今日", "助理", "工作台", "空间", "知识", "系统"]) {
    await expect(global.getByRole("link", { name: new RegExp(label) })).toBeVisible();
  }
  await expect(page.getByRole("heading", { level: 1, name: "今日 / 注意力" })).toBeVisible();
  await global.getByRole("link", { name: /空间/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
  await expect(page.getByRole("heading", { level: 1, name: "空间 / 项目" })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1, name: "今日 / 注意力" })).toBeVisible();
});

test("M4 unsupported handoff preserves the complete Legacy route", async ({ page }) => {
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305#detail");
  const handoff = page.getByRole("link", { name: "在现有 Cockpit 中继续" });
  await expect(handoff).toHaveAttribute(
    "href",
    "https://oc.enjoyapier.cloud/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305#detail",
  );
});

test("M4 mobile shell opens a focused context navigator", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=map&kind=projects");
  await page.getByRole("button", { name: "打开上下文导航" }).click();
  const dialog = page.getByRole("dialog", { name: "上下文导航" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("link", { name: /目标/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=goals$/);
  await expect(dialog).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M4 admission gate distinguishes logged-out from connection failure", async ({ page }) => {
  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ login_required: true, authed: false, user: null, principal: null }),
  }));
  await page.goto("/?v=map&kind=projects");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "进入 Cockpit" })).toBeVisible();
  await expect(page.getByLabel("用户名")).toBeFocused();

  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => route.fulfill({ status: 503, contentType: "application/json", body: "{}" }));
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "无法确认当前会话" })).toBeVisible();
  await expect(page.getByText("这是连接故障，不是“未登录”")).toBeVisible();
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
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("今日 / 注意力");
  await expect(page).toHaveURL(/\/non-existent-spa-route$/);
});

test("390px layout remains usable and keyboard focus is visible", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/milestones/m1");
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
