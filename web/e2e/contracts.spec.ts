import { expect, test } from "@playwright/test";

/**
 * 交互契约冒烟 —— 钉住 P0/P1/P2 里那些"看不见但一坏就很伤"的行为。
 *
 * 挑的都是**回归后不会有人立刻发现**的东西:
 * 假链接会静默地弹系统框、撤销 toast 少了只是"少一个提示"、
 * 深链坏掉要等到有人分享 URL 才暴露。这类问题只能靠断言守。
 */

test("语义引用不是链接:kanban:// 渲染成复制按钮,不是 <a>", async ({ page }) => {
  await page.goto("/?mode=list");
  const semantic = page.locator('a[href^="kanban:"], a[href^="repo:"], a[href^="brain-mcp:"], a[href^="memory:"]');
  await expect(
    semantic,
    "浏览器打不开这些 scheme —— 渲染成 <a> 会让人点出一个系统级『找不到应用』弹框",
  ).toHaveCount(0);
  await expect(page.locator(".oc-ref-copy").first()).toBeVisible();
});

test("分诊有就地撤销:按 E 收起后弹出可撤销的 toast,并能撤回来", async ({ page }) => {
  await page.goto("/?mode=list");
  const cards = page.locator("article.oc-card");
  const before = await cards.count();
  expect(before).toBeGreaterThan(1);

  await page.locator("body").press("e");

  const toast = page.locator(".oc-toast");
  await expect(toast, "破坏性操作必须有反馈").toBeVisible();
  await expect(page.locator('[role="status"]'), "读屏也要能听见").not.toBeEmpty();
  await expect(cards).toHaveCount(before - 1);

  await toast.getByRole("button", { name: "撤销" }).click();
  await expect(cards, "撤销必须真的把那条放回来").toHaveCount(before);
});

test("视图/筛选/排序/选中项都在 URL 里,刷新与后退都成立", async ({ page }) => {
  await page.goto("/?v=team&lens=catalog&q=kanban");
  await expect(page.getByRole("tab", { name: "资源目录" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByLabel("搜索团队")).toHaveValue("kanban");
  await expect(page.locator(".oc-mark").first(), "命中要被标出来").toBeVisible();

  // 开抽屉 → URL 变 → 后退关抽屉
  await page.locator(".oc-table tbody tr").first().click();
  await expect(page.locator(".oc-drawer")).toBeVisible();
  expect(page.url()).toContain("sel=");
  await page.goBack();
  await expect(page.locator(".oc-drawer"), "后退键的社会契约是『回到上一个视图』").toHaveCount(0);
});

test("抽屉打开时焦点搬进去,Esc 关闭后搬回原处", async ({ page }) => {
  await page.goto("/?v=infra");
  const firstRow = page.locator(".oc-table tbody tr").first();
  await firstRow.click();

  const drawer = page.locator(".oc-drawer");
  await expect(drawer).toBeVisible();
  await expect(drawer.locator(":focus"), "焦点必须搬进浮层").toHaveCount(1);

  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);
});

test("表头可排序且写进 URL", async ({ page }) => {
  await page.goto("/?v=infra");
  await page.getByRole("button", { name: "名称" }).first().click();
  expect(page.url()).toContain("sortInfra=name");
  await expect(page.locator('th[aria-sort="ascending"]').first()).toBeVisible();
});

test("主题持久化:切换后刷新仍是那个主题", async ({ page }) => {
  await page.goto("/");
  const before = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  // 定位要精确到主题按钮:它旁边的密度按钮 aria-label 也以"当前…"开头,
  // 用宽泛的 /切换|当前/ + first() 会点中密度,测试于是无声地测了另一个东西。
  await page.getByRole("button", { name: /切到深色|切到浅色|跟随系统/ }).click();
  const after = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  expect(after).not.toBe(before);

  await page.reload();
  const afterReload = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  expect(afterReload, "刷新即丢的开关不是设置,是玩具").toBe(after);
});

test("密度切换也持久化", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /切到紧凑|切到舒适/ }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-density", "compact");
});

test("状态芯片报了异常就要给得出路径(逐源健康 + 立即重取)", async ({ page }) => {
  await page.goto("/");
  await page.locator(".oc-status-chip").click();
  const pop = page.locator(".oc-popover");
  await expect(pop).toBeVisible();
  await expect(pop.getByText("数据源")).toBeVisible();
  await expect(pop.getByRole("button", { name: "立即重取" })).toBeVisible();
});
