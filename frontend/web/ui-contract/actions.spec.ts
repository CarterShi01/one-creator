import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi, mockReportedAutomationApi } from "./fixtures";

test.beforeEach(async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9AgentApi(page);
});

/** The actions on the ribbon, in reading order (group by group, large ones first). */
async function ribbonRefs(page: import("@playwright/test").Page): Promise<string[]> {
  return page.getByRole("toolbar", { name: "功能区" }).locator("[data-action]")
    .evaluateAll((items) => items.map((item) => item.getAttribute("data-action") ?? ""));
}

test("a Project page hands its actions to the person's Agent as one copied sentence", async ({ page }) => {
  // Wide enough that nothing folds into a group's 更多 (narrow windows: layout.spec).
  await page.setViewportSize({ width: 1920, height: 1000 });
  await page.goto("/cockpit?v=projects");
  const ribbon = page.getByRole("toolbar", { name: "功能区" });
  // The collection's actions only. The band never spells out what it acts on.
  await expect.poll(() => ribbonRefs(page)).toEqual(["project/create", "project/organize-all", "project/review-portfolio"]);
  await expect(ribbon).not.toContainText("作用于");
  // The rail entries are not actions: they live in the view area, outside the groups.
  await expect(ribbon.locator('.oc-ribbon__group [data-action]')).toHaveCount(3);
  await expect(ribbon.locator(".oc-ribbon__view").getByRole("button", { name: /等你决定/ })).toBeVisible();

  await page.locator('[data-project-row="algorithm_practice"]').first().click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  // The object's actions replace them. The project is active: 暂停 shows, 继续 does not;
  // dangerous operations close their group.
  await expect.poll(() => ribbonRefs(page)).toEqual([
    "project/save", "project/create-sub", "project/new-page", "project/upload",
    "project/use", "project/plan", "project/share-draft",
    "project/organize", "project/merge", "project/distill", "project/edit", "project/move", "project/pause", "project/trash", "project/archive",
    "project/history",
  ]);
  // No page is open yet: the page operations say why they cannot run.
  for (const ref of ["project/edit", "project/move", "project/trash"]) {
    await expect(ribbon.locator(`[data-action="${ref}"]`)).toHaveAttribute("aria-disabled", "true");
  }
  await expect(ribbon.locator('[data-action="project/organize"]')).not.toHaveAttribute("aria-disabled", "true");

  // Before the click the hover card shows the sentence that will be copied.
  const organize = ribbon.locator('[data-action="project/organize"]');
  await organize.hover();
  const card = page.locator(".oc-ribbon-hover").filter({ hasText: "交给 Agent" });
  await expect(card).toContainText("algorithm_practice");
  await organize.click();
  const toast = page.locator(".oc-ribbon-toast");
  await expect(toast).toContainText("已复制「整理」");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("project/organize");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("algorithm_practice");
  await expect(organize).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: test.info().outputPath("project-actions.png") });
  await toast.getByRole("button", { name: "关闭提示" }).click();
  await expect(toast).toHaveCount(0);
});

test("a disabled operation explains itself and does nothing", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1000 });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  const edit = page.getByRole("toolbar", { name: "功能区" }).locator('[data-action="project/edit"]');
  await expect(edit).toHaveAttribute("aria-disabled", "true");
  await edit.hover();
  await expect(page.locator(".oc-ribbon-hover").filter({ hasText: "现在不能编辑" })).toContainText("先在左侧打开");
  // Playwright treats aria-disabled as not clickable; force the press to prove it does nothing.
  await edit.click({ force: true });
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".oc-ribbon-toast, .oc-ribbon-strip")).toHaveCount(0);
});

test("an action with several ways offers them in a menu that shows each way's sentence", async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/cockpit?v=team");
  const ribbon = page.getByRole("toolbar", { name: "功能区" });
  const caret = ribbon.getByRole("button", { name: "整理团队：选择做法" });
  await caret.click();
  // The menu is named by the caret that opened it.
  const menu = page.getByRole("menu", { name: "整理团队：选择做法" });
  // Three ways; the preview under them is a disabled item the keyboard skips.
  await expect(menu.getByRole("menuitem").and(page.locator(":not([aria-disabled='true'])"))).toHaveText([/^全面整理\s*默认/, /^只查重叠/, /^只查过时/]);
  await expect(menu.locator(".oc-choice-menu__footer")).toHaveAttribute("aria-disabled", "true");
  // The footer always shows what the highlighted way will copy.
  await expect(menu.locator(".oc-choice-menu__footer")).toContainText("请用 OC 的 team/organize 整理我的团队。");
  // Opened by pointer, the first ArrowDown lands on the default way and the second on the next one.
  await page.keyboard.press("ArrowDown");
  await expect(menu.locator(".oc-choice-menu__footer")).toContainText("请用 OC 的 team/organize 整理我的团队。");
  await page.keyboard.press("ArrowDown");
  await expect(menu.locator(".oc-choice-menu__footer")).toContainText("只看职责重叠");
  await page.keyboard.press("Enter");
  await expect(page.locator(".oc-ribbon-toast")).toContainText("已复制「整理团队 · 只查重叠」");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("请用 OC 的 team/organize 整理我的团队，只看职责重叠的成员和能力。");
  // Pressing the button itself copies the default way.
  await ribbon.locator('[data-action="team/organize"]').click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("请用 OC 的 team/organize 整理我的团队。");
});

test("the Agent page starts with its card wall and global actions; one Agent keeps object actions", async ({ page }) => {
  const own = ["agent/inventory", "agent/resume", "agent/archive-session", "agent/organize-sessions", "agent/archive-selected-sessions", "agent/rename", "agent/disconnect"];
  // Agent now has the same first-screen information architecture as the other resources.
  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("list", { name: "全部 Agent" })).toBeVisible();
  await expect.poll(() => ribbonRefs(page)).toEqual(["agent/connect", "agent/overview", "agent/review-sessions"]);
  await expect(page.locator('[data-agent-row="agent-claude-studio"]')).toContainText("Claude Code · Singapore 2");
  await page.locator('[data-agent-row="agent-claude-studio"]').click();
  await expect(page.getByRole("article", { name: "Claude Code · Singapore 2" })).toBeVisible();
  await expect.poll(() => ribbonRefs(page)).toEqual(own);
  // 接入 Agent keeps what was open underneath and gives it back on close.
  await page.goto("/cockpit?v=agent&agent=agent-codex-laptop");
  const codex = page.locator("article.oc-object h1");
  const name = await codex.innerText();
  await page.getByRole("navigation", { name: "Agent 资源" }).getByRole("link", { name: "接入 Agent", exact: true }).click();
  await expect(page).toHaveURL(/agent_view=connect/);
  const dialog = page.getByRole("dialog", { name: "接入 Agent" });
  await expect(dialog).toContainText("在浏览器确认");
  await expect(codex).toHaveText(name);
  await dialog.getByRole("button", { name: "完成" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL(/agent=agent-codex-laptop/);
  await page.goto("/cockpit?v=agent&agent=agent-claude-studio");
  // 归档这次会话 organizes (spec 9.11); 断开 is dangerous and closes its group.
  await expect.poll(() => ribbonRefs(page)).toEqual(own);
  await expect(page.getByRole("toolbar", { name: "功能区" }).locator('[data-action="agent/disconnect"]')).toHaveAttribute("data-danger", "true");
});

test("a server without actions shows no action buttons and nothing else changes", async ({ page }) => {
  await page.route((url) => url.pathname === "/v1/actions", (route) => route.fulfill({ status: 404, json: { detail: "not found" } }));
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect.poll(() => ribbonRefs(page)).toEqual([]);
  await expect(page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: /等你决定/ })).toBeVisible();
  await expect(page.locator('.oc-explorer [data-resource-path="resources"]')).toBeVisible();
});
