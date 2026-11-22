import { expect, test, type Page } from "@playwright/test";
import {
  mockM5Api,
  mockM6KnowledgeSystemApi,
  mockM6TodayApi,
  mockReportedAutomationApi,
  mockM8OperationsApi,
  mockM9AgentApi,
  mockProbeApi,
} from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9AgentApi(page);
});

async function capture(page: Page, name: string) {
  if (process.env.OC_CAPTURE_LAYOUT === "1") {
    await page.screenshot({ path: `test-results/layout-${name}.png`, fullPage: true });
  }
}

test("desktop shell reserves a compact level-zero bar and a 224px unified navigation", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  // 自动化 › 中控 still uses the identity band (the four resources moved onto the resource page).
  await page.goto("/cockpit?v=automation");
  await expect(page.getByRole("heading", { level: 1, name: "中控" })).toBeVisible();

  const topbar = page.locator(".oc-system-top-bar");
  const navigation = page.locator(".oc-context-shell__navigation");
  const workspace = page.locator(".oc-context-shell__workspace");
  const identity = page.locator(".oc-identity-band");
  await expect.poll(async () => (await topbar.boundingBox())?.height).toBe(48);
  await expect.poll(async () => (await identity.boundingBox())?.height).toBe(72);
  await expect(page.locator(".oc-identity-band__judgement")).toHaveCount(0);
  await expect(page.getByText("对话负责判断，Authority 负责动作")).toHaveCount(0);
  await expect.poll(async () => Math.round((await navigation.boundingBox())?.width ?? 0)).toBe(224);
  await expect.poll(async () => Math.round((await workspace.boundingBox())?.width ?? 0)).toBe(1216);

  await page.getByRole("button", { name: "收起业务导航" }).click();
  await expect(page.getByRole("button", { name: "展开业务导航" })).toBeVisible();
  await expect.poll(async () => Math.round((await navigation.boundingBox())?.width ?? 0)).toBe(64);
  await expect.poll(async () => Math.round((await workspace.boundingBox())?.width ?? 0)).toBe(1376);
  await expect(page).toHaveURL(/v=automation$/);
});

test("Team cross-role work unfolds in recursive A0 and the selected Role owns one A2 row", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await expect(navigation.getByRole("link", { name: "项目", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(navigation.locator(".oc-application-navigation__sections small")).toHaveCount(0);
  await navigation.getByRole("link", { name: "团队", exact: true }).click();
  await expect(navigation.locator('.oc-application-navigation__sections[data-depth="1"] > li > .oc-application-navigation__section-row > a')).toHaveText(["角色与能力"]);

  await expect(navigation.getByRole("link", { name: "角色与能力" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("navigation", { name: /Role 分区/ })).toHaveCount(0);
  await capture(page, "team-root-desktop");
  await page.getByRole("treeitem", { name: /^operator ctxg:/i }).click();
  const sections = page.getByRole("navigation", { name: "operator Role 分区" });
  await expect(sections).toBeVisible();
  const tabs = sections.getByRole("link");
  await expect(tabs).toHaveCount(4);
  const boxes = await tabs.evaluateAll((links) => links.map((link) => link.getBoundingClientRect().top));
  expect(new Set(boxes.map(Math.round)).size).toBe(1);
  await expect.poll(async () => Math.round((await sections.boundingBox())?.height ?? 0)).toBe(48);
  await expect(tabs.nth(0)).toHaveText("概况");
  await expect(tabs.nth(3)).toContainText("Tools");
  await capture(page, "team-desktop");
});

test("navigation is Agent · 项目 · 团队 · 工作 · 自动化 · 系统 and Work owns board and graph", async ({ page }) => {
  test.slow();
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await page.goto("/cockpit?v=work&project=algorithm_practice");
  await expect(navigation.locator(".oc-application-navigation__domains > li > .oc-application-navigation__domain-row > a > span:first-of-type")).toHaveText(["Agent", "项目", "团队", "工作", "自动化", "系统"]);
  await expect(navigation.locator('.oc-application-navigation__sections[data-depth="1"] > li > .oc-application-navigation__section-row > a')).toHaveText(["看板", "依赖图"]);
  const taskTabs = page.getByRole("navigation", { name: "工作视图" });
  await expect(taskTabs.getByRole("link")).toHaveText(["看板", "依赖图", "项目自动化"]);
  await expect(taskTabs.getByRole("link", { name: "看板" })).toHaveAttribute("aria-current", "page");
  await capture(page, "task-board-desktop");
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await expect(page.locator('.oc-resource-page[data-module="work"]')).toHaveAttribute("data-selected", "true");
  await expect(page.getByText("AGENT 执行", { exact: true })).toBeVisible();
  await capture(page, "task-object-desktop");
  await page.getByRole("link", { name: "看依赖图 · 3 个 Task" }).click();
  await expect(page).toHaveURL(/v=work&work_view=dag&project=algorithm_practice&task=305$/);
  await expect(page.locator('.oc-resource-page[data-module="work"]')).toHaveAttribute("data-selected", "false");
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(taskTabs.getByRole("link", { name: "依赖图" })).toHaveAttribute("aria-current", "page");
  await capture(page, "task-dag-desktop");
  await taskTabs.getByRole("link", { name: "看板" }).click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice&task=305/);
  await page.goto("/cockpit?v=onboarding&system=architecture");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "文件" })).toBeVisible();
  await page.goto("/cockpit?v=onboarding&system=infra");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "信息集成" })).toBeVisible();
});

test("Project page: the collection fills the middle, an object narrows it and the rail stays", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects");
  await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
  const region = page.locator(".oc-resource-page[data-module=\"project\"]");
  await expect(region).toHaveAttribute("data-selected", "false");
  await expect(page.getByRole("group", { name: "功能区" }).getByRole("button", { name: /新建项目/ })).toBeVisible();
  await expect(page.getByRole("complementary", { name: "待决定与改动记录" })).toBeVisible();
  await capture(page, "project-collection-desktop");

  await page.locator('[data-project-row="algorithm_practice"] > button').click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(region).toHaveAttribute("data-selected", "true");
  // The ribbon now holds the object's actions; the collection's 新建项目 is gone, not greyed.
  const ribbon = page.getByRole("group", { name: "功能区" });
  await expect(ribbon.getByRole("button", { name: /新建项目/ })).toHaveCount(0);
  await expect(ribbon.getByRole("button", { name: /新建一页/ })).toBeVisible();
  await expect(page.getByRole("tree", { name: "项目目录" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "项目内容目录" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "project-object-desktop");

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "project-object-mobile");
});

test("a failed task-count read leaves the project page usable", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  // The project facts compose Work board counts; an Authority failure there shows unknown counts, not an error page.
  await page.route("**/v1/work/board?*", (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "authority unavailable" }) }));
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice&path=resources");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByRole("link", { name: "进行中 — · 阻塞 — · 就绪 —" })).toBeVisible();
  await expect(page.locator('[data-resource-path="resources/memory.md"]')).toBeVisible();
});

test("Work under a Project filter exposes its local automation definition and Project dispatch", async ({ page }) => {
  await page.goto("/cockpit?v=work&work_view=automation&project=algorithm_practice");
  const taskTabs = page.getByRole("navigation", { name: "工作视图" });
  await expect(taskTabs.getByRole("link")).toHaveText(["看板", "依赖图", "项目自动化"]);
  await expect(taskTabs.getByRole("link", { name: "自动化" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { name: /如何持续运行/ })).toBeVisible();
  await expect(page.getByText("resources/automation.md", { exact: true })).toBeVisible();
  await expect(page.locator(".oc-project-automation__route")).toHaveCount(0);
  await expect(page.locator(".oc-project-automation__policy").getByRole("button", { name: "暂停本项目派发" })).toBeVisible();
});

test("a retired project DAG link opens the Work dependency graph with its Task selected", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=tasks&task_view=dag&project=algorithm_practice&task=305&sel=305");
  await expect(page).toHaveURL(/\/cockpit\?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305$/);
  await expect(page.getByRole("heading", { level: 1, name: "DP 状态定义复盘" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "工作视图" }).getByRole("link", { name: "依赖图" })).toHaveAttribute("aria-current", "page");
});

test("mobile Team keeps the selected Role page in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=team&team_node=role%3Aoc.runtime.ui-fixture%3Ateam%252Foperator");
  const detail = page.getByRole("article", { name: "operator Role 概况" });
  await expect(detail).toBeVisible();
  await expect(detail.getByRole("heading", { level: 2, name: "operator" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "operator Role 分区" }).getByRole("link")).toHaveText(["概况", "Skills 1", "MCP 0", "Tools 1"]); // managed metadata here carries no MCP bindings
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-role-mobile");
});

test("compact shell opens the same business tree as a modal sheet", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=team");
  await page.getByRole("button", { name: "展开业务导航" }).click();
  const sheet = page.getByRole("dialog", { name: "业务导航" });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("link", { name: "角色与能力" })).toHaveAttribute("aria-current", "page");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-mobile-navigation");
});

test("Project hierarchy and tags replace Goal and Area navigation", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects");
  // A child project sits under its parent in the one list.
  await expect(page.locator("[data-project-row]")).toHaveText([/学习/, /algorithm_practice/]);
  await expect(page.locator('[data-project-row="algorithm_practice"]')).toHaveAttribute("style", /--depth: 1/);
  await page.goto("/cockpit?v=projects&tag=knowledge");
  await expect(page.getByRole("button", { name: "#knowledge ✕" })).toBeVisible();
  await expect(page.locator("[data-project-row]")).toHaveText([/algorithm_practice/]);
  await capture(page, "project-tree-desktop");
});

test("an opened project returns to the collection with its tag filter", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects&tag=knowledge");
  await page.locator('[data-project-row="algorithm_practice"] > button').click();
  await expect(page).toHaveURL(/\?v=projects&tag=knowledge&obj=project%3Aalgorithm_practice$/);
  await page.getByRole("tree", { name: "项目目录" }).getByRole("treeitem", { name: /全部项目/ }).click();
  await expect(page).toHaveURL(/\?v=projects&tag=knowledge$/);
  await expect(page.locator("[data-project-row]")).toHaveText([/algorithm_practice/]);
});

test("自动化 › 执行 and Infra expose stable focused work modes", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=automation&automation_view=running");
  const runtime = page.getByRole("navigation", { name: "自动化", exact: true });
  await expect(runtime.getByRole("link")).toHaveText(["中控", /^消息/, "执行", "定时"]);
  await expect(runtime.locator("small")).toHaveCount(0);
  await expect(runtime.getByRole("link", { name: "执行" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".oc-dispatch-lease")).toHaveCount(1);
  await expect(page.locator(".oc-dispatch-project")).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "agent-dispatch-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "agent-dispatch-mobile");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=automation&automation_view=schedules");
  await expect(page.getByRole("navigation", { name: "自动化类型" })).toHaveCount(0);
  await expect(page.getByText("这些定时任务跑在各个 Agent 自己那边。OC 只记录，不执行也不触发。")).toBeVisible();

  await page.goto("/cockpit?v=onboarding&system=infra&axis=layer");
  const infra = page.getByRole("navigation", { name: "基础设施工作视角" });
  await expect(infra.getByRole("link")).toHaveText(["能力库存", "拓扑分层", "风险缺口", "能力承载"]);
  await expect(infra.locator("small")).toHaveCount(0);
  await expect(page.locator(".oc-m8-infra-topology")).toBeVisible();
  await capture(page, "infra-topology-desktop");
});

test("Agent owns connections while System keeps access and diagnosis", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("region", { name: "已接入的 Agent" })).toBeVisible();
  await expect(page.getByText("Session", { exact: true })).toHaveCount(0);
  await page.getByRole("navigation", { name: "Agent 视图" }).getByRole("link", { name: "接入新 Agent" }).click();
  await expect(page.getByRole("heading", { name: "让 Agent 接入 OC" })).toBeVisible();
  // With no announced public origin, the setup contract is the OC origin this browser is talking to.
  await expect(page.getByRole("region", { name: "接入 Agent" })).toContainText(`${new URL(page.url()).origin}/mcp`);
  await expect(page.locator('a[href*="oc.enjoyapier.cloud/setup"]')).toHaveCount(0);

  await page.goto("/cockpit?v=onboarding&connection_view=programs");
  const connections = page.getByRole("navigation", { name: "接入与权限工作视角" });
  await expect(connections.getByRole("link")).toHaveText(["程序访问", "外部工具", "成员与权限"]);
  await expect(connections.getByRole("link", { name: "成员与权限" })).toHaveAttribute(
    "href", "/cockpit?v=onboarding&connection_view=members",
  );

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=onboarding&connection_view=programs");
  await expect(page.getByRole("table", { name: "程序访问凭据" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  const ledger = page.locator(".oc-m6-ledger-table");
  expect(await ledger.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);

  await page.goto("/cockpit?v=onboarding&connection_view=external-tools");
  await expect(page.getByRole("table", { name: "外部工具状态" })).toBeVisible();
  await expect(page.getByText("合同漂移", { exact: true })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  await page.goto("/cockpit?v=onboarding&system=health&health_view=connections");
  await expect(page).toHaveURL(/system=health$/);
  await expect(page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link")).toHaveText(["数据源", "存储"]);
});

test("optional receipt detail opens as a dismissible drawer without reserving workspace width", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=onboarding&system=health&health_view=storage");

  const main = page.locator(".oc-floorplan__main");
  const detail = page.getByRole("complementary", { name: "详情" });
  await expect(detail).toHaveCount(0);
  await expect(page.locator(".oc-m6-health-index > button[aria-current='true']")).toHaveCount(0);
  const widthBefore = (await main.boundingBox())?.width;

  await page.getByRole("button", { name: /beijing/ }).click();
  await expect(page).toHaveURL(/source=beijing/);
  await expect(detail).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toBeVisible();
  const widthWithDrawer = (await main.boundingBox())?.width;
  expect(widthBefore).toBeDefined();
  expect(Math.round(widthWithDrawer ?? 0)).toBe(Math.round(widthBefore ?? 0));
  await capture(page, "health-detail-drawer");

  await page.getByRole("button", { name: "关闭详情" }).click();
  await expect(page).not.toHaveURL(/source=/);
  await expect(detail).toHaveCount(0);
  await expect(page.getByText("mount_ok=true · usage_percent=94")).toBeVisible();
});

test("Team uses a Role page while Architecture retains persistent split inspection", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=team");
  await expect(page.locator(".oc-floorplan")).toHaveAttribute("data-has-secondary", "true");
  await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Team 团队概况" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Team Role 分区" })).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toHaveCount(0);

  await page.goto("/cockpit?v=onboarding&system=architecture");
  const floorplan = page.locator(".oc-floorplan");
  await expect(floorplan).toHaveAttribute("data-detail-open", "true");
  await expect(floorplan).toHaveAttribute("data-detail-presentation", "split");
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
});

test("desktop business tree scrolls independently while the OC version stays fixed", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 560 });
  await page.goto("/cockpit?v=team");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["Agent", "系统"]) {
    await navigation.getByRole("button", { name: `展开${label}` }).click();
  }
  const scroll = page.locator(".oc-application-navigation__scroll");
  await expect.poll(() => scroll.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  const [navigationBox, versionBox] = await Promise.all([navigation.boundingBox(), page.locator(".oc-application-navigation__version").boundingBox()]);
  expect(navigationBox).not.toBeNull(); expect(versionBox).not.toBeNull();
  expect(Math.round(versionBox!.y + versionBox!.height)).toBe(Math.round(navigationBox!.y + navigationBox!.height));
  await expect(page.getByText("版本 v2.3.0", { exact: true })).toBeVisible();
});
