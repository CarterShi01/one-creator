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

test("团队长列表启用浏览器原生屏外渲染跳过", async ({ page }) => {
  await page.goto("/?v=team");
  await expect(page.getByRole("heading", { name: "团队" })).toBeVisible();
  const firstRow = page.locator(".oc-table tbody tr").first();
  await expect(firstRow).toBeVisible();
  expect(await firstRow.evaluate((element) => getComputedStyle(element).contentVisibility)).toBe("auto");
});
