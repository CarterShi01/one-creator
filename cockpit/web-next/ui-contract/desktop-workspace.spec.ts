import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import axe from "axe-core";
import { canonicalizeRoute, formatRoute, patchRoute, resolveSurface } from "../../frontend-core/src/index";
import { DESKTOP_ACCOUNT_HREF, DESKTOP_CONNECTION_HREF, readWorkspacePresentation, withWorkspacePresentation } from "../../workspace/src/platform/presentation";
import {
  m5SpacePageFixture, m9AgentCenterFixture, m9RuntimeCenterFixture, mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi,
  mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9WorkbenchApi, mockProbeApi,
} from "./fixtures";

const desktop = (href: string) => withWorkspacePresentation(href, "desktop", "https://oc.example/cockpit");
const shell = '[data-workspace-shell="desktop"]';
const screenshot = (page: Page, name: string) => page.screenshot({ path: join("output", "desktop-workspace", `${name}.png`), fullPage: true });

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
});

test("presentation URLs preserve only the explicit hint without widening URL or route authority", () => {
  expect(readWorkspacePresentation("/cockpit?surface=desktop")).toBe("desktop");
  for (const value of ["native", "Desktop", "browser", "1"]) expect(readWorkspacePresentation(`/cockpit?surface=${value}`)).toBe("browser");
  const canonical = canonicalizeRoute("/cockpit?v=workbench&workbench=execution&session=session-m9&surface=desktop#task");
  expect(canonical.href).toBe("/cockpit?v=agent&agent_view=execution&session=session-m9&surface=desktop#task");
  expect(formatRoute(canonical.snapshot)).toBe(canonical.href);
  expect(resolveSurface(canonical.href).surfaceId).toBe("agent.execution");
  expect(patchRoute("/cockpit?v=map&kind=projects&obj=project%3Aone&surface=desktop", { ptab: "work", work_view: "dag" }).href)
    .toBe("/cockpit?v=map&kind=projects&obj=project%3Aone&ptab=work&work_view=dag&surface=desktop");
  expect(canonicalizeRoute("/cockpit?surface=native").href).toBe("/cockpit");
  expect(desktop("/cockpit?v=agent#focus")).toBe("/cockpit?v=agent&surface=desktop#focus");
  for (const href of ["/account", "/setup", "/api/auth/start", "https://other.example/cockpit", "//other.example/cockpit", DESKTOP_ACCOUNT_HREF, DESKTOP_CONNECTION_HREF]) {
    expect(desktop(href)).toBe(href);
  }
});

test("one desktop sidebar contains all registered primary and nested product destinations", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.locator(shell)).toBeVisible();
  await expect(page.locator(".oc-system-top-bar, .oc-next-mobile-nav")).toHaveCount(0);
  const navigation = page.getByRole("navigation", { name: "业务导航", exact: true });
  await expect(navigation).toHaveCount(1);
  const ids = ["today", "chat", "agent", "space", "system", "agent-runtime", "agent-connections", "agent-knowledge", "agent-automation", "projects", "team", "notebook", "architecture", "team-roles", "team-build", "team-governance", "team-learning", "connections", "integrations", "health", "infrastructure"];
  const found = new Set<string>();
  const collect = async () => {
    for (const destination of await navigation.locator("[data-navigation-id]:visible").all()) {
      const id = await destination.getAttribute("data-navigation-id");
      if (!id) throw new Error("Visible destinations must retain their registered navigation identity.");
      found.add(id);
      await expect(destination).toHaveAttribute("href", /surface=desktop/);
    }
  };
  await collect();
  await navigation.getByRole("button", { name: "展开空间", exact: true }).click();
  await navigation.getByRole("button", { name: "展开团队", exact: true }).click();
  await collect();
  await navigation.getByRole("button", { name: "展开系统", exact: true }).click();
  await collect();
  expect([...found].sort()).toEqual([...ids].sort());
  await expect(navigation.getByRole("link", { name: "Agent 与连接", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "团队", exact: true })).toHaveCount(0);
  await expect(page.locator("[data-desktop-header]")).not.toContainText(/BUILD|MILESTONE|LOCAL|M[0-9]/);
  await expect(navigation).not.toContainText(/BUILD|LOCAL/);
  expect(await page.evaluate(() => "oc" in window)).toBe(false);
});

test("desktop category preview keeps one branch open without changing the current work", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  const before = page.url();
  await navigation.getByRole("button", { name: "展开空间", exact: true }).click();
  await expect(page).toHaveURL(before);
  await expect(page.getByRole("heading", { name: "运行中心", exact: true, level: 1 })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "项目", exact: true })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "知识同步", exact: true })).toHaveCount(0);
  await navigation.getByRole("button", { name: "展开系统", exact: true }).click();
  await expect(navigation.getByRole("link", { name: "项目", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "健康", exact: true })).toBeVisible();
  await navigation.getByRole("link", { name: "健康", exact: true }).click();
  await expect(page).toHaveURL(/system=health.*surface=desktop/);
});

test("domain navigation remains available when the sidebar or its branch is collapsed", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  const views = page.getByRole("navigation", { name: "Agent 工作视角" });
  await expect(views).toBeHidden();
  await navigation.getByRole("button", { name: "收起Agent", exact: true }).click();
  await expect(views).toBeVisible();
  await expect(views.getByRole("link")).toHaveText(["运行中心", "Agent 与连接", "知识同步", "自动化"]);
  await views.getByRole("link", { name: "知识同步", exact: true }).click();
  await expect(navigation.getByRole("link", { name: "知识同步", exact: true })).toBeVisible();
  await expect(views).toBeHidden();
  await page.locator("[data-desktop-collapse]").click();
  await expect(views).toBeVisible();
  await views.getByRole("link", { name: "自动化", exact: true }).click();
  await expect(page.getByRole("navigation", { name: "自动化类型" }).getByRole("link")).toHaveText(["项目自动执行", "定时任务"]);
});

test("wide project directory is optional and releases at least 200 pixels without losing entity tabs", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(desktop("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work"));
  const panel = page.locator("#project-directory-panel");
  const trigger = page.locator("[data-desktop-project-directory-trigger]");
  await expect(panel).toBeHidden();
  const focused = (await page.locator(".oc-project-main").boundingBox())?.width;
  await trigger.click();
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("tree", { name: "项目目录" })).toBeVisible();
  const browsing = (await page.locator(".oc-project-main").boundingBox())?.width;
  if (!focused || !browsing) throw new Error("Project work must have measurable bounds in both modes.");
  expect(focused - browsing).toBeGreaterThanOrEqual(200);
  await panel.getByRole("button", { name: "关闭项目目录", exact: true }).click();
  await expect(panel).toBeHidden();
  await expect(trigger).toBeFocused();
  await expect(page.getByRole("navigation", { name: "项目页面" }).getByRole("link")).toHaveText(["概况", "内容", "工作"]);
  await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容", exact: true }).click();
  await expect(page).toHaveURL(/ptab=content.*surface=desktop/);
  await expect(panel).toBeHidden();
  await screenshot(page, "1440-focused-project-content");
});

test("narrow project chooser is modal and restores context and focus on Escape", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 664 });
  await page.goto(desktop("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=dag&task=305"));
  const before = page.url();
  const trigger = page.locator("[data-desktop-project-directory-trigger]");
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "项目目录", exact: true });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("searchbox", { name: "查找项目" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog.locator(":focus")).toHaveCount(1);
  await screenshot(page, "900-project-chooser");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  await expect(page).toHaveURL(before);
  await expect(page.locator(".oc-project-main")).toBeInViewport();
  expect(await page.locator(".oc-project-main").evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
});

test("desktop Messages omits browser Push enrollment while retaining the actual disposition mutation", async ({ page }) => {
  const notificationRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/notifications/")) notificationRequests.push(request.url());
  });
  await page.goto(desktop("/cockpit"), { waitUntil: "domcontentloaded" });
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await expect(page.locator(".oc-m6-notification-setup")).toHaveCount(0);
  await expect(page.getByText("MOBILE SIGNAL", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "在这台 iPhone 开启通知" })).toHaveCount(0);
  await page.getByRole("button", { name: /决定是否调整动态规划训练配比/ }).click();
  const receipt = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/read") && response.request().method() === "POST");
  await page.getByRole("button", { name: "标记已读", exact: true }).click();
  expect((await receipt).status()).toBe(200);
  await expect(page.getByRole("button", { name: "标记已读", exact: true })).toHaveCount(0);
  expect(notificationRequests).toEqual([]);
  await expect(page).toHaveURL(/surface=desktop/);
});

for (const presentation of [
  { name: "browser", path: "/cockpit", width: 1440 },
  { name: "mobile browser", path: "/cockpit", width: 390 },
  { name: "Mobile Next", path: "/m", width: 390 },
]) {
  test(`${presentation.name} Messages retains browser Push enrollment`, async ({ page }) => {
    await page.setViewportSize({ width: presentation.width, height: 844 });
    await page.goto(presentation.path, { waitUntil: "domcontentloaded" });
    await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
    await expect(page.getByLabel("手机通知")).toBeVisible();
    await expect(page.getByRole("button", { name: "在这台 iPhone 开启通知" })).toBeVisible();
  });
}

const scenarios = [
  { name: "messages", path: "/cockpit", surface: "today.attention", text: "决定是否调整动态规划训练配比" },
  { name: "external-agent", path: "/cockpit?v=chat", surface: "chat.conversation", text: "此处只展示 Provider 上报事实，不接管原生会话。" },
  { name: "agent-runtime", path: "/cockpit?v=agent", surface: "agent.runtime", text: "DP 状态定义现场" },
  { name: "agent-connections", path: "/cockpit?v=agent&agent_view=connections", surface: "agent.connections", text: "Founder Agent" },
  { name: "agent-knowledge", path: "/cockpit?v=agent&agent_view=knowledge", surface: "agent.knowledge", text: "来源范围" },
  { name: "agent-automation", path: "/cockpit?v=agent&agent_view=automation", surface: "agent.automation.projects", text: "项目自动执行" },
  { name: "agent-schedules", path: "/cockpit?v=agent&agent_view=automation&automation_view=schedules", surface: "agent.automation.schedules", text: "每日复盘" },
  { name: "agent-execution", path: "/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305", surface: "agent.execution", text: "algorithm_practice · Task #305" },
  { name: "projects", path: "/cockpit?v=map&kind=projects", surface: "space.projects.index", text: "项目就是目录" },
  { name: "project-overview", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice", surface: "space.project.overview", text: "建立可复盘的算法训练闭环。" },
  { name: "project-intent", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&extension=intent", surface: "space.project.intent-extension", text: "形成稳定的算法推导能力" },
  { name: "project-content", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=content", surface: "space.project.content", text: "项目资料" },
  { name: "project-work", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work", surface: "space.project.work", text: "DP 状态定义复盘" },
  { name: "team-roles", path: "/cockpit?v=map&kind=team", surface: "space.team.roles", text: "2 / 2 Roles" },
  { name: "team-build", path: "/cockpit?v=map&kind=team&team_area=build", surface: "space.team.build", text: "告诉团队，你希望它接下来会什么" },
  { name: "team-governance", path: "/cockpit?v=map&kind=team&team_area=governance", surface: "space.team.governance", text: "从候选判断到声明治理" },
  { name: "team-learning", path: "/cockpit?v=map&kind=team&team_area=learning", surface: "space.team.learning", text: "能力优化任务" },
  { name: "team-object", path: "/cockpit?v=map&kind=team&obj=role%3Aarchitect", surface: "space.team.object", text: "约束系统边界并审阅演进证据。" },
  { name: "notebook", path: "/cockpit?v=notebook&notebook=source", surface: "notebook", text: "人的笔记" },
  { name: "architecture", path: "/cockpit?v=map&kind=architecture", surface: "space.architecture", text: "Role 架构与运行边界" },
  { name: "system-access", path: "/cockpit?v=onboarding&connection_view=programs", surface: "system.connections", text: "外部程序凭据" },
  { name: "system-integrations", path: "/cockpit?v=onboarding&system=integrations", surface: "system.integrations", text: "这里展示常驻 Agent 能提供的系统能力和外部连接" },
  { name: "system-health", path: "/cockpit?v=onboarding&system=health", surface: "system.health", text: "数据源健康" },
  { name: "system-infrastructure", path: "/cockpit?v=onboarding&system=infra", surface: "system.infrastructure", text: "基础设施承重图" },
];

for (const scenario of scenarios) {
  test(`1440px desktop ${scenario.name} renders the actual shared entity surface`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(desktop(scenario.path));
    await expect(page.locator(`[data-workspace-surface="${scenario.surface}"]`)).toBeVisible();
    await expect(page.getByText(scenario.text).filter({ visible: true }).first()).toBeVisible({ timeout: 45_000 });
    await expect(page.locator('[data-desktop-sidebar]')).toHaveCount(1);
    await expect(page.locator(".oc-next-mobile-bar, .oc-system-top-bar")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    await screenshot(page, `1440-${scenario.name}`);
  });
}

for (const scenario of scenarios.filter((item) => ["messages", "agent-runtime", "project-overview", "project-content", "system-health"].includes(item.name))) {
  test(`900px desktop ${scenario.name} retains one sidebar and usable work surface`, async ({ page }) => {
    await page.setViewportSize({ width: 900, height: 664 });
    await page.goto(desktop(scenario.path));
    await expect(page.getByText(scenario.text).filter({ visible: true }).first()).toBeVisible();
    await expect.poll(async () => (await page.locator("[data-desktop-sidebar]").boundingBox())?.width).toBe(216);
    await expect.poll(async () => (await page.locator("[data-desktop-header]").boundingBox())?.height).toBe(40);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    await expect(page.locator("[data-desktop-account]")).toBeInViewport();
    await screenshot(page, `900-${scenario.name}`);
  });
}

test("object tabs, Task DAG, history and refresh retain desktop presentation and selected context", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(desktop("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice"));
  const tabs = page.getByRole("navigation", { name: "项目页面" });
  await expect(tabs.getByRole("link")).toHaveText(["概况", "内容", "工作"]);
  await tabs.getByRole("link", { name: "内容", exact: true }).click();
  await page.getByRole("button", { name: /resources/ }).click();
  await page.getByRole("button", { name: /^文件 memory\.md/ }).click();
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
  await expect(page).toHaveURL(/surface=desktop/);
  await tabs.getByRole("link", { name: "工作", exact: true }).click();
  await page.getByRole("button", { name: /任务 #305.*DP 状态定义复盘/ }).click();
  await page.getByRole("button", { name: "进入执行 DAG · 3 个 Task →" }).click();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page).toHaveURL(/work_view=dag&task=305(?:&sel=305)?&surface=desktop/);
  await screenshot(page, "1440-project-dag");
  await page.reload();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page.getByText("执行 TASK #305 · 最终集成", { exact: true })).toBeVisible();
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await navigation.getByRole("link", { name: "Agent", exact: true }).click();
  await expect(page.getByRole("heading", { name: "运行中心", exact: true, level: 1 })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/work_view=dag&task=305(?:&sel=305)?&surface=desktop/);
  await page.goForward();
  await expect(page).toHaveURL(/v=agent&surface=desktop/);
  await page.reload();
  await expect(page.locator(shell)).toBeVisible();
});

test("900px selected DAG and long CJK object/account labels stay within the desktop work bounds", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 664 });
  const data = structuredClone(m5SpacePageFixture);
  const project = data.projects[0]!.projects.find((item) => item.slug === "algorithm_practice")!;
  project.title = "超级个体上下文管理与动态规划训练长期项目—保留完整业务意图";
  await page.route("**/api/space/project/algorithm_practice*", (route) => route.fulfill({ json: { ...data, messages: [] } }));
  await page.route("**/api/me", (route) => route.fulfill({ json: {
    login_required: true, authed: true, user: "founder",
    principal: { kind: "founder", id: "e2e", identity: { email: "long-context-owner@example.com", display_name: "超级个体上下文编译器的长期项目负责人" }, permissions: ["runtime.workbench"] },
  } }));
  await page.goto(desktop("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=dag&task=305"));
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: project.title })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await screenshot(page, "900-project-dag-long-labels");
  const trigger = page.getByRole("button", { name: "long-context-owner@example.com account menu" });
  await expect(trigger).toBeInViewport();
  await trigger.click();
  await expect(page.locator(".oc-account-menu__popover")).toBeInViewport();
  await screenshot(page, "900-long-account-menu");
});

test("Agent exact-plan knowledge mutation uses the existing shared authority and retains desktop context", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent&agent_view=knowledge"), { waitUntil: "domcontentloaded" });
  await page.getByLabel("来源范围").selectOption("session|session-m9");
  await page.getByLabel("Project 落点").selectOption("project://algorithm_practice");
  await page.getByRole("button", { name: "生成更新计划" }).click();
  await expect(page).toHaveURL(/agent_view=knowledge&run=rrun_.*surface=desktop/);
  await expect(page.getByRole("heading", { name: "精确更新计划", level: 2 })).toBeVisible();
  await expect(page.getByText("a".repeat(64))).toBeVisible();
  await page.getByRole("button", { name: "批准这一版计划" }).click();
  await expect(page.getByText("1 条 Owner 回执")).toBeVisible();
  await screenshot(page, "1440-agent-knowledge-receipt");
});

test("Team governance confirms one existing authority write without presentation-owned mutation state", async ({ page }) => {
  let writes = 0;
  await page.route("**/api/team/drafts/draft-m8/decision", async (route) => {
    expect(route.request().method()).toBe("POST");
    writes += 1;
    await route.fulfill({ json: { ok: true, decision: "approved", audit: { receipt_id: "desktop-governance-once" } } });
  });
  await page.goto(desktop("/cockpit?v=map&kind=team&team_area=governance"));
  await page.getByRole("button", { name: "批准晋级" }).click();
  await expect(page.getByRole("alertdialog", { name: "确认团队治理动作" })).toBeVisible();
  await page.getByRole("button", { name: "确认写入" }).click();
  await expect(page.getByText(/desktop-governance-once/)).toBeVisible();
  expect(writes).toBe(1);
  await expect(page).toHaveURL(/surface=desktop/);
});

test("System program admission uses the existing one-time credential flow", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=onboarding&connection_view=programs"));
  await expect(page.getByRole("table", { name: "程序访问凭据" }).getByText("Codex", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "添加程序访问" }).click();
  await page.getByLabel("连接名称").fill("desktop-runner");
  await page.getByRole("button", { name: "创建一次性配置" }).click();
  await expect(page.getByText("desktop-runner 的一次性配置")).toBeVisible();
  await expect(page.getByText(/fixture-secret/)).toBeVisible();
  await expect(page).toHaveURL(/surface=desktop/);
});

test("palette keyboard, focus containment and persisted collapse do not change business routes", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  const trigger = page.locator("[data-desktop-command-trigger]");
  await trigger.focus();
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog", { name: "前往工作面" });
  const search = palette.getByRole("combobox");
  await expect(search).toBeFocused();
  await search.fill("治理");
  await expect(palette.getByRole("option")).toHaveCount(1);
  await screenshot(page, "palette");
  await page.keyboard.press("Escape");
  await expect(palette).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Meta+k");
  await expect(search).toBeFocused();
  await search.fill("team");
  await page.keyboard.press("ArrowDown");
  await expect(palette.getByRole("option").nth(1)).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("Tab");
  await expect(palette.locator(":focus")).toHaveCount(1);
  await search.focus();
  await search.fill("治理");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/team_area=governance&surface=desktop/);
  await expect(page.getByRole("heading", { name: "从候选判断到声明治理" })).toBeVisible();
  await page.locator("[data-desktop-collapse]").click();
  await expect(page.locator(shell)).toHaveAttribute("data-sidebar-collapsed", "true");
  await expect.poll(async () => (await page.locator("[data-desktop-sidebar]").boundingBox())?.width).toBe(56);
  await screenshot(page, "collapsed");
  await page.reload();
  await expect(page.locator(shell)).toHaveAttribute("data-sidebar-collapsed", "true");
  await page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "Agent", exact: true }).click();
  await expect(page).toHaveURL(/v=agent&surface=desktop/);
  await page.locator("[data-desktop-collapse]").click();
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "知识同步" })).toBeVisible();
});

test("bottom account opens upward with official native management, safe connection and scoped logout", async ({ page }) => {
  let logout = 0;
  await page.route("**/api/auth/logout", (route) => { logout += 1; return route.fulfill({ json: { ok: true } }); });
  await page.setViewportSize({ width: 900, height: 664 });
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByRole("heading", { name: "运行中心", exact: true, level: 1 })).toBeVisible();
  const trigger = page.getByRole("button", { name: "builder@example.com account menu" });
  await trigger.click();
  const popover = page.locator(".oc-account-menu__popover");
  await expect(popover.getByRole("link", { name: "Account & settings" })).toHaveAttribute("href", DESKTOP_ACCOUNT_HREF);
  await expect(popover.getByRole("link", { name: "Account & settings" })).toHaveAttribute("target", "_blank");
  await expect(popover.getByRole("link", { name: "Account & settings" })).toHaveAttribute("rel", "noopener noreferrer");
  await expect(page.getByRole("link", { name: "连接设置", exact: true })).toHaveAttribute("href", DESKTOP_CONNECTION_HREF);
  await expect(page.getByRole("link", { name: "连接设置", exact: true })).toHaveAttribute("target", "_blank");
  await expect(page.getByRole("link", { name: "连接设置", exact: true })).toHaveAttribute("rel", "noopener noreferrer");
  const boxes = await Promise.all([trigger.boundingBox(), popover.boundingBox()]);
  expect(boxes[1]!.y + boxes[1]!.height).toBeLessThan(boxes[0]!.y);
  await expect(popover).toBeInViewport();
  await screenshot(page, "900-account-menu");
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await trigger.click();
  await popover.getByRole("button", { name: "Sign out" }).click();
  await expect.poll(() => logout).toBe(1);
});

test("component preferences filter sidebar and palette while hidden deep links retain recovery", async ({ page }) => {
  await page.route("**/api/home", (route) => route.fulfill({ json: {
    schema: "contextoctopus.home/1", account: { id: "acct_builder", email: "builder@example.com" },
    instances: [{ id: "private", enabled_components: ["core", "projects"] }], primary_instance_id: "private",
    next_action: "open_cockpit", catalog_version: 1, billing_mode: "preview",
  } }));
  await page.goto(desktop("/cockpit?v=map&kind=projects"));
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await expect(navigation.locator('[data-navigation-id="agent"], [data-navigation-id="today"], [data-navigation-id="chat"], [data-navigation-id="team"]')).toHaveCount(0);
  await page.keyboard.press("Control+k");
  await page.getByRole("combobox").fill("agent");
  await expect(page.getByRole("option")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.goto(desktop("/cockpit?v=agent&agent_view=knowledge"), { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Work is hidden in this Workspace." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Manage Components in Account settings" })).toHaveAttribute("href", DESKTOP_ACCOUNT_HREF);
  await expect(page.locator("iframe")).toHaveCount(0);
});

test("expired identity retains the desktop login return without mounting privileged business UI", async ({ page }) => {
  await page.route("**/api/me", (route) => route.fulfill({ json: { login_required: true, authed: false, principal: null } }));
  await page.goto("/cockpit?v=agent&agent_view=knowledge&surface=desktop&auth_error=sign_in_expired");
  await expect(page.locator(".oc-admission-gate")).toContainText("本次登录请求已经过期");
  const href = await page.getByRole("link", { name: "继续登录" }).getAttribute("href");
  expect(new URL(href!, "https://oc.example").searchParams.get("return_to")).toBe("/cockpit?v=agent&agent_view=knowledge&surface=desktop");
  await expect(page.locator(shell)).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
});

test("presentation cannot bypass denied execution permission", async ({ page }) => {
  await page.route("**/api/me", (route) => route.fulfill({ json: {
    login_required: true, authed: true, user: "founder",
    principal: { kind: "founder", id: "e2e", permissions: ["automation.manage"] },
  } }));
  await page.goto(desktop("/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305"));
  await expect(page.getByRole("heading", { name: "无法确认执行现场权限" })).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
});

test("offline and missing Provider remain explicit and never masquerade as available runtime", async ({ page, context }) => {
  const runtime = structuredClone(m9RuntimeCenterFixture);
  runtime.partial = true;
  runtime.sources.omnigent = { availability: "unavailable", observed_at: runtime.observed_at, error: { code: "provider_unavailable", message: "Omnigent auth file has no usable credential" } };
  runtime.resources.agents = []; runtime.resources.hosts = []; runtime.sessions = [];
  await page.route("**/api/agent-center?*", (route) => route.fulfill({ json: { ...structuredClone(m9AgentCenterFixture), observed_at: runtime.observed_at, runtime } }));
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByText("运行凭证不可用，Agent 与历史现场暂时无法读取。", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "开始新工作" }).click();
  const dialog = page.getByRole("dialog", { name: "开始新工作" });
  await expect(dialog.getByLabel("Agent")).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "进入工作现场" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await context.setOffline(true);
  await expect(page.locator(".oc-desktop-workspace__offline")).toContainText("当前离线");
  await expect(page.getByRole("link", { name: "检查连接" })).toHaveAttribute("href", DESKTOP_CONNECTION_HREF);
  await screenshot(page, "offline-provider-unavailable");
  await context.setOffline(false);
});

test("connection fault is not silently converted into a login gate and keeps safe recovery", async ({ page }) => {
  await page.route("**/api/me", (route) => route.abort("failed"));
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByRole("heading", { name: "无法确认当前会话" })).toBeVisible();
  await expect(page.getByRole("link", { name: "连接设置" })).toHaveAttribute("href", DESKTOP_CONNECTION_HREF);
  await expect(page.locator(".oc-admission-gate")).toHaveCount(0);
});

test("desktop chrome and keyboard palette have no serious accessibility violations", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByRole("heading", { name: "运行中心", exact: true, level: 1 })).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  for (const palette of [false, true]) {
    if (palette) await page.keyboard.press("Control+k");
    const violations = await page.evaluate(async () => {
      const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
      return (await runner.run()).violations.filter((item) => item.impact === "serious" || item.impact === "critical");
    });
    expect(violations).toEqual([]);
  }
});
