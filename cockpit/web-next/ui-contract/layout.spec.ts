import { expect, test, type Page } from "@playwright/test";
import {
  mockM5Api,
  mockM6KnowledgeSystemApi,
  mockM6TodayApi,
  mockM7AssistantApi,
  mockM8OperationsApi,
  mockM9WorkbenchApi,
  mockProbeApi,
} from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockM7AssistantApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
});

async function capture(page: Page, name: string) {
  if (process.env.OC_CAPTURE_LAYOUT === "1") {
    await page.screenshot({ path: `test-results/layout-${name}.png`, fullPage: true });
  }
}

test("desktop shell reserves a compact level-zero bar and a 224px unified navigation", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=chat");
  await expect(page.getByRole("heading", { name: "Resident Hermes" })).toBeVisible();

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
  await expect(page).toHaveURL(/v=chat/);
});

test("level two unfolds inside the left tree and Team alone adds horizontal level three", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=map&kind=projects");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await expect(navigation.getByRole("link", { name: /项目/ })).toHaveAttribute("aria-current", "page");
  await expect(navigation.locator("li[data-current=true] .oc-application-navigation__sections a")).toHaveText(["项目", "团队", "笔记", "架构"]);
  await expect(navigation.locator(".oc-application-navigation__sections small")).toHaveCount(0);
  await navigation.getByRole("link", { name: /团队/ }).click();

  const tertiary = page.getByRole("navigation", { name: "团队工作面" });
  await expect(tertiary).toBeVisible();
  const tabs = tertiary.getByRole("link");
  await expect(tabs).toHaveCount(4);
  const boxes = await tabs.evaluateAll((links) => links.map((link) => link.getBoundingClientRect().top));
  expect(new Set(boxes.map(Math.round)).size).toBe(1);
  await expect.poll(async () => Math.round((await tertiary.boundingBox())?.height ?? 0)).toBe(48);
  await expect(tabs.nth(0)).toHaveText("Role 目录");
  await expect(tabs.nth(3)).toHaveText("任务");
  await capture(page, "team-desktop");
});

test("Space keeps Project, Team, Notebook and Architecture while Work lives inside Project", async ({ page }) => {
  test.slow();
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work");
  await expect(navigation.locator("li[data-current=true] .oc-application-navigation__sections a")).toHaveText(["项目", "团队", "笔记", "架构"]);
  const taskTabs = page.getByRole("navigation", { name: "工作视图" });
  await expect(taskTabs.getByRole("link")).toHaveText(["看板", "执行 DAG"]);
  await expect(taskTabs.getByRole("link", { name: "看板" })).toHaveAttribute("aria-current", "page");
  await capture(page, "task-board-desktop");
  await page.getByRole("button", { name: /DP 状态定义复盘/ }).click();
  await page.getByRole("button", { name: /进入执行 DAG/ }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=dag&task=305/);
  await expect(page.locator('.oc-floorplan[data-floorplan="F7-graph-object-detail"]')).toBeVisible();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
  await expect(taskTabs.getByRole("link", { name: "执行 DAG" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("ATTEMPT / SESSION")).toBeVisible();
  await capture(page, "task-dag-desktop");
  await taskTabs.getByRole("link", { name: "看板" }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305/);
  await page.getByRole("button", { name: /进入执行 DAG/ }).click();
  await expect(page).toHaveURL(/work_view=dag&task=305/);
  await page.getByRole("navigation", { name: "工作视图" }).getByRole("link", { name: "看板" }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305/);
  await page.goto("/?v=notebook&notebook=source");
  await expect(navigation.getByRole("link", { name: "笔记", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { level: 1, name: "笔记", exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "笔记三级导航" })).toHaveCount(0);
  await page.goto("/?v=map&kind=architecture");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveCount(0);
  await page.goto("/?v=onboarding&system=infra");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "信息集成" })).toBeVisible();
});

test("Project overview uses the workspace width and keeps directory facts in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice");
  const overview = page.locator(".oc-m5-project-overview");
  const summary = overview.locator(".oc-project-summary");
  const facts = overview.locator("aside.oc-m5-object-facts");
  const [overviewBox, summaryBox, factsBox] = await Promise.all([overview.boundingBox(), summary.boundingBox(), facts.boundingBox()]);
  expect(overviewBox).not.toBeNull();
  expect(summaryBox).not.toBeNull();
  expect(factsBox).not.toBeNull();
  expect(overviewBox!.width).toBeGreaterThan(800);
  expect(summaryBox!.width).toBeGreaterThan(480);
  expect(factsBox!.x).toBeGreaterThan(summaryBox!.x + summaryBox!.width - 1);
  await expect(facts.getByText("目录信息")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "project-overview-desktop");

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(facts).toBeVisible();
  const [mobileSummary, mobileFacts] = await Promise.all([summary.boundingBox(), facts.boundingBox()]);
  expect(mobileSummary).not.toBeNull();
  expect(mobileFacts).not.toBeNull();
  expect(mobileFacts!.y).toBeGreaterThan(mobileSummary!.y + mobileSummary!.height);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "project-overview-mobile");
});

test("a direct DAG renders its selected Task without a separate project-index read", async ({ page }) => {
  let indexReads = 0;
  await page.route("**/api/space-index?*", (route) => {
    indexReads += 1;
    return route.abort();
  });

  await page.goto("/?v=map&kind=tasks&task_view=dag&project=algorithm_practice&task=305&sel=305");
  await expect(page.getByRole("heading", { level: 2, name: "DP 状态定义复盘" })).toBeVisible();
  await expect(page.locator('[data-project-row="algorithm_practice"]')).toBeVisible();
  expect(indexReads).toBe(0);
});

test("mobile Team keeps the selected Role page in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=map&kind=team&team_node=role%3Ateam%252Foperator");
  const detail = page.getByRole("article", { name: "operator Role 详情" });
  await expect(detail).toBeVisible();
  await expect(detail.getByRole("button", { name: "打开 Role 对象与治理详情 →" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("Chat has no false level-three navigation and keeps its session index in content", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=chat&assistant_session=session-m7");
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: /聊天/ })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".oc-page-tabs")).toHaveCount(0);
  const index = page.locator(".oc-m7-session-index");
  const workspace = page.locator(".oc-context-shell__workspace");
  const [indexBox, workspaceBox] = await Promise.all([index.boundingBox(), workspace.boundingBox()]);
  expect(indexBox).not.toBeNull();
  expect(workspaceBox).not.toBeNull();
  expect(indexBox!.x).toBeGreaterThanOrEqual(workspaceBox!.x);
  expect(Math.round(indexBox!.width)).toBeGreaterThanOrEqual(287);
  expect(Math.round(indexBox!.width)).toBeLessThanOrEqual(289);
  await capture(page, "assistant-desktop");
});

test("compact shell opens the same business tree as a modal sheet", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=map&kind=team");
  await page.getByRole("button", { name: "展开业务导航" }).click();
  const sheet = page.getByRole("dialog", { name: "业务导航" });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("link", { name: /团队/ })).toHaveAttribute("aria-current", "page");
  await expect(sheet.getByRole("link", { name: /架构/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-mobile-navigation");
});

test("Project hierarchy and tags replace Goal and Area navigation", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=map&kind=projects");
  const learning = page.locator('button[data-restoration-key="project:learning"]');
  await expect(learning).toBeVisible();
  await learning.locator(".oc-project-tree__glyph").click();
  await expect(page.getByRole("treeitem", { name: /algorithm_practice/ })).toBeVisible();
  await page.goto("/?v=map&kind=projects&tag=goal");
  await expect(page.getByText("#goal")).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /algorithm_practice/ })).toBeVisible();
  await expect(page.locator('button[data-restoration-key="project:learning"]')).toHaveCount(0);
  await capture(page, "project-tree-desktop");
});

test("object headers return to their semantic parent and preserve index context", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=map&kind=projects&tag=goal&q=algorithm");
  await expect(page.getByRole("link", { name: "返回项目" })).toHaveCount(0);
  const project = page.getByRole("treeitem", { name: /algorithm_practice/ });
  await project.click();

  const back = page.getByRole("link", { name: "返回项目" });
  await expect(back).toHaveAttribute("href", "/?v=map&kind=projects&tag=goal&q=algorithm");
  await expect.poll(async () => Math.round((await back.boundingBox())?.width ?? 0)).toBe(36);
  await page.getByRole("button", { name: "打开结构化意图 →" }).click();
  await expect(back).toHaveAttribute("href", "/?v=map&kind=projects&tag=goal&q=algorithm");
  await capture(page, "project-object-semantic-back");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "project-object-semantic-back-mobile");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await back.click();
  await expect(page).toHaveURL(/\?v=map&kind=projects&tag=goal&q=algorithm$/);
  await expect(project).toBeFocused();
});

test("Runtime Center and Infra expose stable level-three work modes", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=workbench");
  const runtime = page.getByRole("navigation", { name: "运行中心工作视角" });
  await expect(runtime.getByRole("link")).toHaveText(["全部现场", "自动化现场", "运行配置"]);
  await expect(runtime.locator("small")).toHaveCount(0);
  await expect(runtime.getByRole("link", { name: /全部现场/ })).toHaveAttribute("aria-current", "page");
  const filters = page.locator(".oc-m9-session-filters > label");
  await expect(filters.nth(3)).toContainText("Workspace");
  await expect(filters.nth(4)).toContainText("项目");
  await expect(page.getByLabel("Workspace").locator("option")).toHaveText(["全部 Workspace", "未识别 Workspace", "algorithm_practice · Singapore 2"]);
  await page.getByLabel("Workspace").selectOption("workspace://algorithm-practice");
  await expect(page.getByText("DP 状态定义现场")).toBeVisible();
  await expect(page.getByText("等待范围确认")).toHaveCount(0);
  await page.getByLabel("Workspace").selectOption("all");
  await expect(page.getByLabel("项目")).toHaveValue("all");
  await expect(page.getByLabel("项目").locator("option")).toHaveText(["全部项目", "未关联项目", "algorithm_practice"]);
  await expect(page.getByText("找到要继续的现场")).toHaveCount(0);
  await capture(page, "runtime-live-desktop");
  await runtime.getByRole("link", { name: /运行配置/ }).click();
  await expect(page.locator(".oc-m9-table-scroll")).toBeVisible();

  await page.goto("/?v=onboarding&system=infra&axis=layer");
  const infra = page.getByRole("navigation", { name: "基础设施工作视角" });
  await expect(infra.getByRole("link")).toHaveText(["能力库存", "拓扑分层", "风险缺口", "能力承载"]);
  await expect(infra.locator("small")).toHaveCount(0);
  await expect(page.locator(".oc-m8-infra-topology")).toBeVisible();
  await capture(page, "infra-topology-desktop");
});

test("System Connections separates operational status, onboarding, program access and diagnosis", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=onboarding");
  const connections = page.getByRole("navigation", { name: "接入与权限工作视角" });
  await expect(connections.getByRole("link")).toHaveText(["机器与 Agent", "接入新机器", "程序访问", "外部工具", "成员与权限"]);
  await expect(connections.getByRole("link", { name: "成员与权限" })).toHaveAttribute(
    "href", "/?v=onboarding&connection_view=members",
  );
  await expect(page.getByRole("table", { name: "机器与 Agent 状态" })).toBeVisible();
  await expect(page.getByText("Session", { exact: true })).toHaveCount(0);

  await connections.getByRole("link", { name: "接入新机器" }).click();
  await expect(page.getByRole("heading", { name: "给 Agent 发一句话" })).toBeVisible();
  await expect(page.getByText("其他安装方式", { exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=onboarding&connection_view=programs");
  await expect(page.getByRole("table", { name: "程序访问凭据" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  const ledger = page.locator(".oc-m6-ledger-table");
  expect(await ledger.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);

  await page.goto("/?v=onboarding&connection_view=external-tools");
  await expect(page.getByRole("table", { name: "外部工具状态" })).toBeVisible();
  await expect(page.getByText("合同漂移", { exact: true })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  await page.goto("/?v=onboarding&system=health&health_view=connections");
  await expect(page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link")).toHaveText(["数据源", "存储", "连接诊断"]);
  await expect(page.getByRole("heading", { level: 1, name: "连接诊断" })).toBeVisible();
});

test("optional receipt detail opens as a dismissible drawer without reserving workspace width", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=onboarding&system=health&health_view=storage");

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
  await page.goto("/?v=map&kind=team");
  await expect(page.locator(".oc-floorplan")).toHaveAttribute("data-has-secondary", "true");
  await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Team Role 详情" })).toBeVisible();
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toHaveCount(0);

  await page.goto("/?v=map&kind=architecture");
  const floorplan = page.locator(".oc-floorplan");
  await expect(floorplan).toHaveAttribute("data-detail-open", "true");
  await expect(floorplan).toHaveAttribute("data-detail-presentation", "split");
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
});

test("desktop business tree scrolls independently while the OC version stays fixed", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 560 });
  await page.goto("/?v=map&kind=team");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["工作台", "系统"]) {
    await navigation.getByRole("button", { name: `展开${label}` }).click();
  }
  const scroll = page.locator(".oc-application-navigation__scroll");
  await expect.poll(() => scroll.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  const [navigationBox, versionBox] = await Promise.all([navigation.boundingBox(), page.locator(".oc-application-navigation__version").boundingBox()]);
  expect(navigationBox).not.toBeNull(); expect(versionBox).not.toBeNull();
  expect(Math.round(versionBox!.y + versionBox!.height)).toBe(Math.round(navigationBox!.y + navigationBox!.height));
  await expect(page.getByText("v2.3.0", { exact: true })).toBeVisible();
});
