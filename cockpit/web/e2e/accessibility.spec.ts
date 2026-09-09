import { expect, test } from "@playwright/test";

test("核心壳层有明确地标、当前页和可见键盘焦点", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("banner")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  await expect(page.getByRole("main")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "今日" })).toHaveCount(1);
  await expect(page.getByRole("navigation", { name: "主导航" })
    .getByRole("button", { name: "消息" }).first()).toHaveAttribute("aria-current", "page");

  await page.keyboard.press("Tab");
  const focused = page.locator(":focus-visible");
  await expect(focused).toHaveCount(1);
  const outline = await focused.evaluate((node) => getComputedStyle(node).outlineStyle);
  expect(outline).not.toBe("none");
});

test("命令面板可由键盘打开、检索、关闭并归还焦点", async ({ page }) => {
  await page.goto("/");
  const trigger = page.getByRole("button", { name: "打开导航面板" });
  await trigger.focus();
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Control+p");
  const dialog = page.getByRole("dialog", { name: "命令面板" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("textbox")).toBeFocused();
  await page.keyboard.type("工作");
  await expect(dialog.getByRole("button").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("390px 手机底栏触控目标不少于 44px 且状态不只依赖颜色", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/");
  const buttons = page.getByRole("navigation", { name: "手机导航" }).getByRole("button");
  await expect(buttons).toHaveCount(4);

  for (let index = 0; index < 4; index += 1) {
    const box = await buttons.nth(index).boundingBox();
    expect(box, `第 ${index + 1} 个底栏入口必须可见`).not.toBeNull();
    expect(box!.height, `第 ${index + 1} 个底栏入口过矮`).toBeGreaterThanOrEqual(44);
  }

  await expect(buttons.filter({ hasText: "今日" })).toHaveAttribute("aria-current", "page");
  const runtime = page.getByRole("navigation", { name: "手机导航" })
    .getByRole("button", { name: "工作台", exact: true });
  await runtime.click();
  await expect(runtime).toHaveAttribute("aria-current", "page");

  const more = buttons.filter({ hasText: "更多" });
  await more.click();
  await expect(page.getByRole("menuitem").first()).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu", { name: "更多页面" })).toBeHidden();
  await expect(more).toBeFocused();
});

test("390px 主内容的筛选与动作也有 44px 触控区", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "今日" })).toBeVisible();
  const targets = page.locator("main button:visible, header button:visible");
  const count = await targets.count();
  expect(count).toBeGreaterThan(4);
  for (let index = 0; index < count; index += 1) {
    const box = await targets.nth(index).boundingBox();
    if (!box) continue;
    expect(box.height, `主内容第 ${index + 1} 个操作过矮`).toBeGreaterThanOrEqual(44);
  }
});
