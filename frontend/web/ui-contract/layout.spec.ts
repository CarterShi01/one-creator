import { expect, test, type Page } from "@playwright/test";
import {
  mockM5Api,
  mockM6KnowledgeSystemApi,
  mockM6TodayApi,
  mockReportedAutomationApi,
  mockM8OperationsApi,
  mockM9WorkbenchApi,
  mockProbeApi,
} from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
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
  await page.goto("/cockpit?v=chat");
  await expect(page.getByRole("heading", { name: "Agent 能力", exact: true })).toBeVisible();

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

test("Team cross-role work unfolds in recursive A0 and the selected Role owns one A2 row", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=map&kind=projects");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await expect(navigation.getByRole("link", { name: /项目/ })).toHaveAttribute("aria-current", "page");
  await expect(navigation.locator('.oc-application-navigation__sections[data-depth="1"] > li > .oc-application-navigation__section-row > a')).toHaveText(["项目", "团队", "笔记", "架构"]);
  await expect(navigation.locator(".oc-application-navigation__sections small")).toHaveCount(0);
  await navigation.getByRole("link", { name: /团队/ }).click();

  await expect(navigation.getByRole("link", { name: "角色与能力" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "能力建设" })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "治理", exact: true })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "能力优化" })).toBeVisible();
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

test("Space keeps Project, Team, Notebook and Architecture while Work lives inside Project", async ({ page }) => {
  test.slow();
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work");
  await expect(navigation.locator('.oc-application-navigation__sections[data-depth="1"] > li > .oc-application-navigation__section-row > a')).toHaveText(["项目", "团队", "笔记", "架构"]);
  const taskTabs = page.getByRole("navigation", { name: "工作视图" });
  await expect(taskTabs.getByRole("link")).toHaveText(["看板", "执行 DAG", "自动化"]);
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
  await page.goto("/cockpit?v=notebook&notebook=source");
  await expect(navigation.getByRole("link", { name: "笔记", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { level: 1, name: "笔记", exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "笔记三级导航" })).toHaveCount(0);
  await page.goto("/cockpit?v=map&kind=architecture");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveCount(0);
  await page.goto("/cockpit?v=onboarding&system=infra");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "信息集成" })).toBeVisible();
});

test("Project overview uses the workspace width and keeps directory facts in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice");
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

test("Project navigation keeps the directory and page chrome while only the content canvas reloads", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=map&kind=projects");
  await expect(page.getByRole("heading", { level: 1, name: "项目就是目录" })).toBeVisible();

  let releaseEntry!: () => void;
  const entryReady = new Promise<void>((resolve) => { releaseEntry = resolve; });
  let entryRequested = false;
  await page.route(/\/v1\/project-intent\/graph\?project=algorithm_practice$/, async (route) => {
    entryRequested = true;
    await entryReady;
    await route.fallback();
  });
  try {
    await page.locator('button[data-restoration-key="project:learning"]').locator("..").locator(".oc-accessible-tree__toggle").click();
    await page.locator('[data-project-row="algorithm_practice"]').click();
    await expect.poll(() => entryRequested).toBe(true);
    await expect(page.locator(".oc-project-rail")).toBeVisible();
    await expect(page.locator('[data-project-row="algorithm_practice"]')).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "项目页面" })).toBeVisible();
    await expect(page.getByText("正在读取工作面")).toBeVisible();
    await capture(page, "project-entry-transition");
  } finally {
    releaseEntry();
  }
  await expect(page.getByText("建立可复盘的算法训练闭环。").first()).toBeVisible();

  let releaseIdentity!: () => void;
  const identityReady = new Promise<void>((resolve) => { releaseIdentity = resolve; });
  let identityRequested = false;
  // The identity-scoped Project read composes from `/v1/projects` only.
  await page.route("**/v1/projects", async (route) => {
    identityRequested = true;
    await identityReady;
    await route.fallback();
  });

  try {
    await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容" }).click();
    await expect.poll(() => identityRequested).toBe(true);
    await expect(page.locator(".oc-project-rail")).toBeVisible();
    await expect(page.locator('[data-project-row="algorithm_practice"]')).toBeVisible();
    await expect(page.getByRole("navigation", { name: "项目页面" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: /团队/ })).toBeVisible();
    await expect(page.getByText("正在读取工作面")).toBeVisible();
    await expect(page.getByRole("heading", { name: "正在组合工作面" })).toHaveCount(0);
    await capture(page, "project-content-transition");
  } finally {
    releaseIdentity();
  }
  await expect(page.getByRole("navigation", { name: "内容视图" }).getByRole("link", { name: "项目资料" })).toHaveAttribute("aria-current", "page");

  let releaseBoard!: () => void;
  const boardReady = new Promise<void>((resolve) => { releaseBoard = resolve; });
  let boardRequests = 0;
  await page.route("**/v1/work/board?*", async (route) => {
    boardRequests += 1;
    await boardReady;
    await route.fallback();
  });
  try {
    await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "工作" }).click();
    await expect.poll(() => boardRequests).toBeGreaterThan(0);
    await expect(page.locator(".oc-project-rail")).toBeVisible();
    await expect(page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "工作" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
    await expect(page.getByText("正在读取工作面")).toBeVisible();
    await capture(page, "project-work-transition");
  } finally {
    releaseBoard();
  }
  await expect(page.locator(".oc-m5-board")).toBeVisible();

  await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "概况" }).click();
  await expect(page.getByText("建立可复盘的算法训练闭环。").first()).toBeVisible();

  let releaseProject!: () => void;
  const projectReady = new Promise<void>((resolve) => { releaseProject = resolve; });
  let projectRequested = false;
  await page.route("**/v1/project-intent/graph?project=learning", async (route) => {
    projectRequested = true;
    await projectReady;
    await route.fallback();
  });
  try {
    await page.locator('[data-project-row="learning"]').click();
    await expect.poll(() => projectRequested).toBe(true);
    await expect(page.locator(".oc-project-rail")).toBeVisible();
    await expect(page.locator('[data-project-row="algorithm_practice"]')).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "学习" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "项目页面" })).toBeVisible();
    await expect(page.getByText("正在读取工作面")).toBeVisible();
    await capture(page, "project-selection-transition");
  } finally {
    releaseProject();
  }
  await expect(page.getByText("持续建立可迁移能力。").first()).toBeVisible();
});

test("a failed Project route refresh keeps its directory and page chrome retryable", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=content");
  await expect(page.getByRole("navigation", { name: "内容视图" }).getByRole("link", { name: "项目资料" })).toHaveAttribute("aria-current", "page");
  // The Project overview composes Work board counts; an Authority failure there fails the route read.
  await page.route("**/v1/work/board?*", async (route) => {
    await route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "authority unavailable" }) });
  });

  await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "概况" }).click();

  await expect(page.locator(".oc-project-rail")).toBeVisible();
  await expect(page.locator('[data-project-row="algorithm_practice"]')).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "概况" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("alert").getByText("工作面没有载入")).toBeVisible();
  await expect(page.getByRole("button", { name: "重新载入" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "权威数据没有到达" })).toHaveCount(0);
});

test("Project Work exposes its local automation definition and readiness", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=automation");
  const taskTabs = page.getByRole("navigation", { name: "工作视图" });
  await expect(taskTabs.getByRole("link")).toHaveText(["看板", "执行 DAG", "自动化"]);
  await expect(taskTabs.getByRole("link", { name: "自动化" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { name: "这个项目如何持续运行" })).toBeVisible();
  await expect(page.getByText("resources/automation.md", { exact: true })).toBeVisible();
  await expect(page.locator(".oc-project-automation__route li")).toHaveText([/定义/, /工作区/, /Runner/, /执行/]);
});

test("a direct DAG renders its selected Task without a separate project-index read", async ({ page }) => {
  // The Project identity composes `/v1/projects` with the Team roster; the
  // Project index reads `/v1/projects` alone. Every Project read here must be
  // an identity read.
  let projectReads = 0;
  let rosterReads = 0;
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path === "/v1/projects") projectReads += 1;
    if (path === "/v1/team/roster") rosterReads += 1;
  });

  await page.goto("/cockpit?v=map&kind=tasks&task_view=dag&project=algorithm_practice&task=305&sel=305");
  await expect(page.getByRole("heading", { level: 2, name: "DP 状态定义复盘" })).toBeVisible();
  await expect(page.locator('[data-project-row="algorithm_practice"]')).toBeVisible();
  expect(projectReads).toBeGreaterThan(0);
  expect(projectReads).toBe(rosterReads);
});

test("mobile Team keeps the selected Role page in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=map&kind=team&team_node=role%3Aoc.runtime.ui-fixture%3Ateam%252Foperator");
  const detail = page.getByRole("article", { name: "operator Role 概况" });
  await expect(detail).toBeVisible();
  await expect(detail.getByRole("heading", { level: 2, name: "operator" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "operator Role 分区" }).getByRole("link")).toHaveText(["概况", "Skills 1", "MCP 0", "Tools 1"]); // managed metadata here carries no MCP bindings
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-role-mobile");
});

test("Provider observations stay in the workspace without a native session index", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=chat");
  const observations = page.getByRole("region", { name: "外部 Agent 能力", exact: true });
  await expect(observations).toBeVisible();
  await expect(page.locator(".oc-page-tabs")).toHaveCount(0);
  await expect(page.locator(".oc-m7-session-index")).toHaveCount(0);
  await expect(observations.getByRole("textbox")).toHaveCount(0);
  const workspace = page.locator(".oc-context-shell__workspace");
  const [providerBox, workspaceBox] = await Promise.all([observations.boundingBox(), workspace.boundingBox()]);
  expect(providerBox).not.toBeNull();
  expect(workspaceBox).not.toBeNull();
  expect(providerBox!.x).toBeGreaterThanOrEqual(workspaceBox!.x);
  expect(providerBox!.x + providerBox!.width).toBeLessThanOrEqual(workspaceBox!.x + workspaceBox!.width + 1);
  await capture(page, "provider-observations-desktop");
});

test("compact shell opens the same business tree as a modal sheet", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=map&kind=team");
  await page.getByRole("button", { name: "展开业务导航" }).click();
  const sheet = page.getByRole("dialog", { name: "业务导航" });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("link", { name: "角色与能力" })).toHaveAttribute("aria-current", "page");
  await expect(sheet.getByRole("link", { name: /架构/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-mobile-navigation");
});

test("Project hierarchy and tags replace Goal and Area navigation", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=map&kind=projects");
  const learning = page.locator('button[data-restoration-key="project:learning"]');
  await expect(learning).toBeVisible();
  await learning.locator("..").locator(".oc-accessible-tree__toggle").click();
  await expect(page.getByRole("treeitem", { name: /algorithm_practice/ })).toBeVisible();
  await page.goto("/cockpit?v=map&kind=projects&tag=knowledge");
  await expect(page.getByText("#knowledge")).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /algorithm_practice/ })).toBeVisible();
  await expect(page.locator('button[data-restoration-key="project:learning"]')).toHaveCount(0);
  await capture(page, "project-tree-desktop");
});

test("object headers return to their semantic parent and preserve index context", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=map&kind=projects&tag=knowledge&q=algorithm");
  await expect(page.getByRole("link", { name: "返回项目" })).toHaveCount(0);
  const project = page.getByRole("treeitem", { name: /algorithm_practice/ });
  await project.click();

  const back = page.getByRole("link", { name: "返回项目" });
  await expect(back).toHaveAttribute("href", "/cockpit?v=map&kind=projects&tag=knowledge&q=algorithm");
  await expect.poll(async () => Math.round((await back.boundingBox())?.width ?? 0)).toBe(36);
  await page.getByRole("navigation", { name: "概况视图" }).getByRole("link", { name: "意图" }).click();
  await expect(back).toHaveAttribute("href", "/cockpit?v=map&kind=projects&tag=knowledge&q=algorithm");
  await capture(page, "project-object-semantic-back");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "project-object-semantic-back-mobile");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await back.click();
  await expect(page).toHaveURL(/\?v=map&kind=projects&tag=knowledge&q=algorithm$/);
  await expect(project).toBeFocused();
});

test("Agent Center and Infra expose stable focused work modes", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=agent");
  const runtime = page.getByRole("navigation", { name: "Agent 工作视角" });
  await expect(runtime.getByRole("link")).toHaveText(["运行中心", "Agent 与连接", "知识同步", "自动化"]);
  await expect(runtime.locator("small")).toHaveCount(0);
  await expect(runtime.getByRole("link", { name: "运行中心" })).toHaveAttribute("aria-current", "page");
  const filters = page.locator(".oc-m9-session-filters > label");
  await expect(filters.nth(3)).toContainText("Workspace");
  await expect(filters.nth(4)).toContainText("项目");
  const workspaceFilter = filters.nth(3).getByRole("combobox");
  await expect(workspaceFilter.locator("option")).toHaveText(["全部 Workspace", "未识别 Workspace", "algorithm_practice · Singapore 2"]);
  await workspaceFilter.selectOption("workspace://algorithm-practice");
  await expect(page.getByText("DP 状态定义现场")).toBeVisible();
  await expect(page.getByText("等待范围确认")).toHaveCount(0);
  await workspaceFilter.selectOption("all");
  await expect(page.getByLabel("项目")).toHaveValue("all");
  await expect(page.getByLabel("项目").locator("option")).toHaveText(["全部项目", "未关联项目", "algorithm_practice"]);
  await expect(page.getByText("找到要继续的现场")).toHaveCount(0);
  await capture(page, "runtime-live-desktop");
  await runtime.getByRole("link", { name: "自动化" }).click();
  await expect(page.getByRole("navigation", { name: "自动化类型" }).getByRole("link")).toHaveText(["项目自动执行", "定时任务"]);
  await expect(page.locator(".oc-m9-project-automation")).toBeVisible();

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
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await expect(page.getByRole("region", { name: "Agent 状态轨道" })).toBeVisible();
  await expect(page.getByText("Session", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "＋ 接入 Agent" }).click();
  await expect(page.getByRole("heading", { name: "让 Agent 接入 OC" })).toBeVisible();
  // With no announced public origin, the setup contract is the OC origin this browser is talking to.
  await expect(page.getByRole("complementary", { name: "接入 Agent" })).toContainText(`${new URL(page.url()).origin}/api/setup`);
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
  await expect(page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link")).toHaveText(["数据源", "存储", "连接诊断"]);
  await expect(page.getByRole("heading", { level: 1, name: "连接诊断" })).toBeVisible();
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
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.locator(".oc-floorplan")).toHaveAttribute("data-has-secondary", "true");
  await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Team 团队概况" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Team Role 分区" })).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toHaveCount(0);

  await page.goto("/cockpit?v=map&kind=architecture");
  const floorplan = page.locator(".oc-floorplan");
  await expect(floorplan).toHaveAttribute("data-detail-open", "true");
  await expect(floorplan).toHaveAttribute("data-detail-presentation", "split");
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
});

test("desktop business tree scrolls independently while the OC version stays fixed", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 560 });
  await page.goto("/cockpit?v=map&kind=team");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["Agent", "系统"]) {
    await navigation.getByRole("button", { name: `展开${label}` }).click();
  }
  const scroll = page.locator(".oc-application-navigation__scroll");
  await expect.poll(() => scroll.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  const [navigationBox, versionBox] = await Promise.all([navigation.boundingBox(), page.locator(".oc-application-navigation__version").boundingBox()]);
  expect(navigationBox).not.toBeNull(); expect(versionBox).not.toBeNull();
  expect(Math.round(versionBox!.y + versionBox!.height)).toBe(Math.round(navigationBox!.y + navigationBox!.height));
  await expect(page.getByText("v2.3.0", { exact: true })).toBeVisible();
});
