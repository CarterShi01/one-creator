import { expect, test } from "@playwright/test";

async function openPalette(page: import("@playwright/test").Page) {
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  const box = page.getByRole("dialog", { name: "命令面板" });
  await expect(async () => {
    await page.keyboard.press("Control+p");
    await expect(box).toBeVisible({ timeout: 1500 });
  }).toPass({ timeout: 15_000 });
  return box;
}

test("⌘P 零模型导航:索引含对象与筛选,且不发模型请求", async ({ page }) => {
  let botCalls = 0;
  await page.route("**/api/bot/runs**", (r) => { botCalls++; return r.abort(); });
  await page.route("**/api/agent/**", (r) => { botCalls++; return r.abort(); });
  await page.goto("/");
  const box = await openPalette(page);
  // 占位符里带出目的地总数 —— 远多于旧的 11 条静态标签
  const ph = await box.getByRole("textbox").getAttribute("placeholder");
  const total = Number(/(\d+) 个目的地/.exec(ph ?? "")?.[1] ?? 0);
  expect(total).toBeGreaterThan(20);
  // 搜一个**对象**(项目),旧 palette 根本索引不到
  await box.getByRole("textbox").fill("one-creator");
  await expect(box.getByRole("button", { name: /one-creator/i }).first()).toBeVisible();
  // 搜一个**筛选**
  await box.getByRole("textbox").fill("lens=health");
  await expect(box.getByRole("button", { name: /team · lens=health/ })).toBeVisible();
  await box.getByRole("button", { name: /team · lens=health/ }).click();
  await expect(page).toHaveURL(/lens=health/);
  expect(botCalls).toBe(0);
});
