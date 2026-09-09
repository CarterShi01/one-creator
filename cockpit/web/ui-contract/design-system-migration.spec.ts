import { expect, test } from "@playwright/test";

test("统一 Tree 支持标准方向键展开、收起与层级导航", async ({ page }) => {
  await page.goto("/?v=map&kind=goals");
  const tree = page.getByRole("treegrid", { name: "空间资源目录" });
  await expect(tree).toBeVisible();

  const goals = tree.getByRole("row", { name: /^目标/ });
  await goals.focus();
  await expect(goals).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(goals).toHaveAttribute("aria-expanded", "false");
  await page.keyboard.press("ArrowRight");
  await expect(goals).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("ArrowDown");
  await expect(tree.getByRole("row", { name: /创业变现/ })).toBeFocused();
});

test("空间入口可重复折叠，资源节点单击即导航", async ({ page }) => {
  await page.goto("/?v=map&kind=goals");
  const space = page.getByRole("button", { name: "空间" });
  const tree = page.getByRole("treegrid", { name: "空间资源目录" });
  await expect(space).toHaveAttribute("aria-expanded", "true");
  await space.click();
  await expect(space).toHaveAttribute("aria-expanded", "false");
  await expect(tree).toBeHidden();
  await space.click();
  await expect(tree).toBeVisible();

  const projects = tree.getByRole("row", { name: /^项目/ });
  await projects.click();
  await expect(page).toHaveURL(/kind=projects/);
  await expect(page.getByRole("heading", { level: 2, name: "项目" })).toBeVisible();
});

test("统一 Dialog 圈定焦点、Escape 关闭并归还触发器", async ({ page }) => {
  await page.goto("/?v=home");
  const trigger = page.getByRole("button", { name: "打开导航面板" });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "命令面板" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("textbox", { name: "搜索对象或跳转页面" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("统一 PageTabs 支持方向键且继续写入既有 URL 参数", async ({ page }) => {
  await page.goto("/?v=assistant&assistant=chat");
  const chat = page.getByRole("tab", { name: "对话" });
  await chat.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "自动化" })).toHaveAttribute("aria-selected", "true");
  await expect(page).toHaveURL(/assistant=automation/);
});
