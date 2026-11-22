import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi, mockReportedAutomationApi } from "./fixtures";

const actions = [
  { ref: "project/save", module: "project", name: "save", title: "存入", target: "project", sentence: "请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。" },
  { ref: "project/organize", module: "project", name: "organize", title: "整理", target: "project", sentence: "请用 OC 的 project/organize 整理项目「{target}」的资料。" },
  { ref: "project/create", module: "project", name: "create", title: "新建项目", target: "", sentence: "请用 OC 的 project/create 帮我新建一个项目。" },
  { ref: "work/plan", module: "work", name: "plan", title: "规划", target: "", sentence: "请用 OC 的 work/plan 帮我把一件事拆成任务。" },
  { ref: "work/explain", module: "work", name: "explain", title: "讲讲结果", target: "task", sentence: "请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。" },
  { ref: "agent/inventory", module: "agent", name: "inventory", title: "盘点", target: "", sentence: "请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。" },
];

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

test("a Project page hands its actions to the person's Agent as one copied sentence", async ({ page }) => {
  await page.route((url) => url.pathname === "/v1/actions", (route) => route.fulfill({ json: { actions, count: actions.length } }));
  await page.goto("/cockpit?v=projects");
  await page.getByRole("treeitem", { name: /学习.*learning/ }).locator(".oc-accessible-tree__toggle").click();
  await page.getByRole("treeitem", { name: /algorithm_practice/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();

  const group = page.getByRole("group", { name: "交给 Agent 做" });
  // Only the actions of this resource: the module-level "新建项目" and other modules stay out.
  await expect(group.getByRole("button")).toHaveText(["存入", "整理"]);
  await group.getByRole("button", { name: "整理" }).click();
  const sentence = "请用 OC 的 project/organize 整理项目「algorithm_practice」的资料。";
  await expect(page.getByRole("status").filter({ hasText: "把这句话发给你的 Agent" })).toBeVisible();
  await expect(page.locator(".oc-module-actions__copied code")).toHaveText(sentence);
  // The floating sentence leaves the page title its full width.
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(sentence);
  await page.screenshot({ path: test.info().outputPath("project-actions.png") });

  await page.getByRole("button", { name: "收起", exact: true }).click();
  await expect(page.getByText("把这句话发给你的 Agent")).toHaveCount(0);
});

test("the Agent page offers its own actions beside connecting an Agent", async ({ page }) => {
  await page.route((url) => url.pathname === "/v1/actions", (route) => route.fulfill({ json: { actions, count: actions.length } }));
  await page.goto("/cockpit?v=agent&agent_view=connections");
  const group = page.getByRole("group", { name: "交给 Agent 做" });
  await expect(group.getByRole("button")).toHaveText(["盘点"]);
  await expect(page.getByRole("button", { name: "＋ 接入 Agent" })).toBeVisible();
});

test("a server without actions shows no action buttons and nothing else changes", async ({ page }) => {
  await page.route((url) => url.pathname === "/v1/actions", (route) => route.fulfill({ status: 404, json: { detail: "not found" } }));
  await page.goto("/cockpit?v=projects");
  await page.getByRole("treeitem", { name: /学习.*learning/ }).locator(".oc-accessible-tree__toggle").click();
  await page.getByRole("treeitem", { name: /algorithm_practice/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByRole("group", { name: "交给 Agent 做" })).toHaveCount(0);
});
