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

/** Commands in the ribbon, without the screen-reader suffix of an Agent action. */
async function ribbonTitles(page: import("@playwright/test").Page): Promise<string[]> {
  const buttons = page.getByRole("group", { name: "功能区" }).locator(".oc-resource-ribbon__command > span:not([aria-hidden]):not(.oc-visually-hidden):not(.oc-resource-ribbon__count)");
  return (await buttons.allTextContents()).map((text) => text.trim());
}

test("a Project page hands its actions to the person's Agent as one copied sentence", async ({ page }) => {
  // Wide enough that no operation folds into 更多 (narrow windows: the layout test below).
  await page.setViewportSize({ width: 1920, height: 1000 });
  await page.goto("/cockpit?v=projects");
  // The collection's actions: 新建项目, 整理全部 and 组合审查, never an object's.
  await expect.poll(() => ribbonTitles(page)).toEqual(["新建项目", "整理全部", "组合审查", "待决定", "改动记录"]);
  await page.locator('[data-project-row="algorithm_practice"] > button').click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  // The object's actions replace them; nothing is greyed out.
  await expect.poll(() => ribbonTitles(page)).toEqual(["记下对话", "新建子项目", "新建一页", "上传", "带上开工", "拆成任务",
    "整理", "合并", "提炼", "编辑", "移动", "回收", "暂停", "继续", "归档", "历史", "待决定", "改动记录"]);
  await expect(page.getByRole("group", { name: "功能区" }).locator("button:disabled")).toHaveCount(0);

  const organize = page.getByRole("group", { name: "功能区" }).locator('[data-action="project/organize"]');
  // Before the click the bar under the ribbon shows the sentence that will be copied.
  await organize.hover();
  const preview = page.locator('.oc-resource-strip[data-preview="true"]');
  await expect(preview).toContainText("点击会复制这句话");
  await expect(preview.locator("code")).toContainText("algorithm_practice");
  await organize.click();
  const strip = page.locator('.oc-resource-strip[role="status"]');
  await expect(strip).toContainText("已复制");
  const sentence = (await strip.locator("code").textContent()) ?? "";
  expect(sentence).toContain("algorithm_practice");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(sentence);
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: test.info().outputPath("project-actions.png") });
  await strip.getByRole("button", { name: "关闭提示" }).click();
  await expect(strip).toHaveCount(0);
});

test("the Agent page offers 接入 Agent on the collection and the Agent's own actions on one Agent", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await expect.poll(() => ribbonTitles(page)).toEqual(["接入 Agent", "待决定", "改动记录"]);
  await page.goto("/cockpit?v=agent&agent=agent-claude-studio");
  await expect.poll(() => ribbonTitles(page)).toEqual(["归档这次会话", "盘点自己", "接着上次干", "整理会话", "改名", "断开", "待决定", "改动记录"]);
});

test("a server without actions shows no action buttons and nothing else changes", async ({ page }) => {
  await page.route((url) => url.pathname === "/v1/actions", (route) => route.fulfill({ status: 404, json: { detail: "not found" } }));
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect.poll(() => ribbonTitles(page)).toEqual(["待决定", "改动记录"]);
  await expect(page.locator('[data-resource-path="resources"]')).toBeVisible();
});
