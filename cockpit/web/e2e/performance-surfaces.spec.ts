import { expect, test } from "@playwright/test";

test("知识正文与索引是独立滚动的双栏阅读器", async ({ page }) => {
  await page.route("**/api/knowledge", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      observed_at: "2026-08-31T00:00:00Z",
      notebook: [{ name: "daily/2026-08-31.md" }],
      memory: {
        global: [{ name: "global-notes.md", ref: "memory://global/global-notes.md", bytes: 38 }],
        projects: [], current: null,
      },
      sources: {},
    }),
  }));
  await page.route("**/api/memory/read?*", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      ref: "memory://global/global-notes.md",
      content: "# Global notes\n\nA raw, on-demand body.",
      bytes: 38, size: 38, truncated: false,
    }),
  }));
  await page.goto("/?v=memory");
  await expect(page.getByRole("heading", { name: "知识" })).toBeVisible();
  const reader = page.locator(".oc-notebook");
  await expect(reader).toBeVisible();
  const columns = await reader.evaluate((element) => getComputedStyle(element).gridTemplateColumns.split(" "));
  expect(columns.length).toBe(2);
  await page.getByRole("button", { name: /global-notes\.md/ }).click();
  await expect(page.locator(".oc-notebook-text")).toContainText("A raw, on-demand body.");
});

test("390px 下知识阅读器改单栏且没有横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=notebook");
  const reader = page.locator(".oc-notebook");
  await expect(reader).toBeVisible();
  const columns = await reader.evaluate((element) => getComputedStyle(element).gridTemplateColumns.split(" "));
  expect(columns.length).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("团队能力全景使用有界画布并保留键盘节点索引", async ({ page }) => {
  await page.goto("/?v=team");
  await expect(page.getByRole("heading", { name: "团队" })).toBeVisible();
  const canvas = page.getByRole("img", { name: /Team 能力全景/ });
  await expect(canvas).toBeVisible();
  expect(await canvas.evaluate((element) => element.clientHeight)).toBeGreaterThanOrEqual(460);
  await page.getByText(/键盘可用节点索引/).click();
  await expect(page.getByRole("button", { name: /architect/ }).first()).toBeVisible();
});
