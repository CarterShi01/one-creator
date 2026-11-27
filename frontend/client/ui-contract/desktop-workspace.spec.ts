import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import { createRequire } from "node:module";
import {
  m5SpacePageFixture, m9DispatchFixture, mockDispatchApi, mockM5Api, mockSpaceAuthorities, mockM6KnowledgeSystemApi,
  mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi,
} from "../../web/ui-contract/fixtures";

// Desktop presentation is set by the client entry, never by a URL hint.
const desktop = (href: string) => href;
// axe-core is a Web contract dependency; resolve it from the Web package that owns it.
const axe = createRequire(new URL("../../web/package.json", import.meta.url))("axe-core") as { source: string };
const shell = '[data-workspace-shell="desktop"]';
const screenshot = (page: Page, name: string) => page.screenshot({ path: join("output", "desktop-workspace", `${name}.png`), fullPage: true });

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9AgentApi(page);
});

test("master integration preserves the Agent fleet wall and global actions beside the new user center", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1000 });
  await page.goto(desktop("/cockpit?v=agent"));
  const cards = page.getByRole("list", { name: "全部 Agent", exact: true });
  await expect(cards).toBeVisible();
  await expect(cards.locator("[data-agent-row]")).toHaveCount(2);
  const actions = () => page.getByRole("toolbar", { name: "功能区" }).locator("[data-action]")
    .evaluateAll((items) => items.map((item) => item.getAttribute("data-action")));
  await expect.poll(actions).toEqual(["agent/connect", "agent/overview", "agent/review-sessions"]);
  const navigation = page.getByRole("navigation", { name: "业务导航", exact: true });
  await expect(navigation.getByRole("link", { name: "用户中心", exact: true })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "运行中心", exact: true })).toBeVisible();
  await cards.locator('[data-agent-row="agent-claude-studio"]').click();
  await expect(page.getByRole("article", { name: "Claude Code · Singapore 2", exact: true })).toBeVisible();
  await expect.poll(actions).toEqual(["agent/inventory", "agent/resume", "agent/archive-session",
    "agent/organize-sessions", "agent/archive-selected-sessions", "agent/rename", "agent/disconnect"]);
});

test("one desktop sidebar contains all registered primary and nested product destinations", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.locator(shell)).toBeVisible();
  await expect(page.locator(".oc-system-top-bar, .oc-next-mobile-nav")).toHaveCount(0);
  const navigation = page.getByRole("navigation", { name: "业务导航", exact: true });
  await expect(navigation).toHaveCount(1);
  const ids = ["agent", "projects", "team", "work", "automation", "system", "user", "projects-all", "projects-types", "team-mine", "team-market",
    "user-inbox", "user-sent", "user-account", "user-bindings", "automation-router", "automation-messages", "automation-running", "automation-schedules", "system-overview", "system-files", "system-members", "system-status"];
  const found = new Set<string>();
  const collect = async () => {
    for (const destination of await navigation.locator("[data-navigation-id]:visible").all()) {
      const id = await destination.getAttribute("data-navigation-id");
      if (!id) throw new Error("Visible destinations must retain their registered navigation identity.");
      found.add(id);
      await expect(destination).not.toHaveAttribute("href", /surface=/);
    }
  };
  await collect();
  for (const label of ["项目", "团队", "用户中心"]) {
    await navigation.getByRole("button", { name: `展开${label}`, exact: true }).click();
    await collect();
  }
  await navigation.getByRole("button", { name: "展开自动化", exact: true }).click();
  await collect();
  await navigation.getByRole("button", { name: "展开运行中心", exact: true }).click();
  await collect();
  expect([...found].sort()).toEqual([...ids].sort());
  await expect(navigation.getByRole("link", { name: "已连接", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "看板", exact: true })).toHaveCount(0);
  await expect(page.locator("[data-desktop-header]")).not.toContainText(/BUILD|MILESTONE|LOCAL|M[0-9]/);
  await expect(navigation).not.toContainText(/BUILD|LOCAL/);
  expect(await page.evaluate(() => "oc" in window)).toBe(false);
});

test("desktop category preview keeps one branch open without changing the current work", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  const before = page.url();
  await navigation.getByRole("button", { name: "展开自动化", exact: true }).click();
  await expect(page).toHaveURL(before);
  await expect(page.getByRole("heading", { name: "Agent", exact: true, level: 1 })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "执行", exact: true })).toBeVisible();
  // Agent and 工作 list only their top level (08-A7).
  await expect(navigation.getByRole("button", { name: "展开工作", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "依赖图", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "接入新 Agent", exact: true })).toHaveCount(0);
  await navigation.getByRole("button", { name: "展开运行中心", exact: true }).click();
  await expect(navigation.getByRole("link", { name: "执行", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "运行状态", exact: true })).toBeVisible();
  // 主机 has no 设置 layer; the only 设置 is this application's, at the bottom left.
  await expect(navigation.getByRole("link", { name: "设置", exact: true })).toHaveCount(0);
  await navigation.getByRole("link", { name: "运行状态", exact: true }).click();
  await expect(page).toHaveURL(/system=health/);
});

test("domain navigation remains available when the sidebar or its branch is collapsed", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  // 接入新 Agent is an action in the operations row, not a second view; collapsing loses nothing.
  await expect(page.getByRole("navigation", { name: "Agent 视图" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "收起Agent", exact: true })).toHaveCount(0);
  await page.goto(desktop("/cockpit?v=agent&agent_view=connect"));
  // 接入 Agent is a modal dialog over the Agent page; closing it leaves the page, which collapses as any other.
  await page.getByRole("dialog", { name: "接入 Agent" }).getByRole("button", { name: "完成" }).click();
  await expect(page).not.toHaveURL(/agent_view=connect/);
  await page.locator("[data-desktop-collapse]").click();
  await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeAttached();
  // 自动化 keeps its own four views in the same place when its branch is collapsed.
  await page.goto(desktop("/cockpit?v=automation&automation_view=schedules"));
  await expect(page.getByRole("heading", { name: "定时", exact: true, level: 1 })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "自动化类型" })).toHaveCount(0);
});

test("the project page keeps its project tree in the explorer column, not in a header drawer", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(desktop("/cockpit?v=projects&obj=project%3Aalgorithm_practice"));
  await expect(page.locator("[data-desktop-project-directory-trigger]")).toHaveCount(0);
  await expect(page.getByRole("tree", { name: "项目目录" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "项目目录" }).getByRole("link", { name: "返回全部项目" })).toBeVisible();
  await screenshot(page, "1440-project-object");
  await page.setViewportSize({ width: 900, height: 664 });
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("desktop Messages omits browser Push enrollment while retaining the actual disposition mutation", async ({ page }) => {
  const notificationRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/v1/notifications/")) notificationRequests.push(request.url());
  });
  await page.goto(desktop("/cockpit?v=automation&automation_view=messages"), { waitUntil: "domcontentloaded" });
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await expect(page.locator(".oc-m6-notification-setup")).toHaveCount(0);
  await expect(page.getByLabel("手机通知")).toHaveCount(0);
  await page.getByRole("button", { name: /决定是否调整动态规划训练配比/ }).click();
  const receipt = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/read") && response.request().method() === "POST");
  await page.getByRole("button", { name: "标记已读", exact: true }).click();
  expect((await receipt).status()).toBe(200);
  await expect(page.getByRole("button", { name: "标记已读", exact: true })).toHaveCount(0);
  expect(notificationRequests).toEqual([]);
  await expect(page).toHaveURL(/\/cockpit/);
});

const scenarios = [
  { name: "home", path: "/cockpit", surface: "projects.index", text: "algorithm_practice" },
  { name: "messages", path: "/cockpit?v=automation&automation_view=messages", surface: "automation.messages", text: "决定是否调整动态规划训练配比" },
  { name: "router", path: "/cockpit?v=automation", surface: "automation.router", text: "设一个中控" },
  { name: "running", path: "/cockpit?v=automation&automation_view=running", surface: "automation.running", text: "algorithm_practice · 任务 #305" },
  { name: "agent-connections", path: "/cockpit?v=agent", surface: "agent.connections", text: "Claude Code · Singapore 2" },
  { name: "agent-object", path: "/cockpit?v=agent&agent=agent-claude-studio", surface: "agent.connections", text: "DP 复盘会话" },
  { name: "agent-connect", path: "/cockpit?v=agent&agent_view=connect", surface: "agent.connect", text: "在浏览器确认" },
  { name: "schedules", path: "/cockpit?v=automation&automation_view=schedules", surface: "automation.schedules", text: "每日复盘" },
  { name: "projects", path: "/cockpit?v=projects", surface: "projects.index", text: "algorithm_practice" },
  { name: "project-overview", path: "/cockpit?v=projects&obj=project%3Aalgorithm_practice", surface: "projects.overview", text: "建立可复盘的算法训练闭环。" },
  { name: "project-content", path: "/cockpit?v=projects&obj=project%3Aalgorithm_practice&path=resources&doc=project%3A%2F%2Falgorithm_practice%2Fcontext%2Fresources%2Fmemory.md", surface: "projects.overview", text: "三次卡顿都发生在状态定义阶段。" },
  { name: "project-work", path: "/cockpit?v=work&project=algorithm_practice", surface: "work.board", text: "DP 状态定义复盘" },
  { name: "team-roles", path: "/cockpit?v=team", surface: "team.roles", text: "个内置" },
  { name: "team-object", path: "/cockpit?v=team&obj=role%3Aarchitect", surface: "team.object", text: "约束系统边界。" },
  { name: "architecture", path: "/cockpit?v=system&system=architecture", surface: "system.architecture", text: "Role 架构与运行边界" },
  { name: "host-overview", path: "/cockpit?v=system", surface: "system.overview", text: "版本" },
  { name: "host-members", path: "/cockpit?v=system&system=members", surface: "system.members", text: "成员" },
  { name: "system-health", path: "/cockpit?v=system&system=health", surface: "system.health", text: "事实台账" },
  { name: "app-settings", path: "/cockpit?v=settings", surface: "app.settings", text: "色调" },
  { name: "work-dag", path: "/cockpit?v=work&work_view=dag&task=305", surface: "work.dag", text: "这件工作的上下游" },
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

for (const scenario of scenarios.filter((item) => ["messages", "running", "project-overview", "project-content", "system-health"].includes(item.name))) {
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
  await page.goto(desktop("/cockpit?v=projects&obj=project%3Aalgorithm_practice"));
  await page.locator('[data-resource-path="resources"]').click();
  await page.locator('[data-resource-path="resources/memory.md"]').click();
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
  await expect(page).toHaveURL(/\/cockpit/);
  await page.getByRole("link", { name: /^进行中 .* 卡住 .* 可以开始/ }).click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice/);
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await page.getByRole("navigation", { name: "任务的两种看法" }).getByRole("link", { name: "依赖图" }).click();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page).toHaveURL(/work_view=dag&project=algorithm_practice&task=305$/);
  await screenshot(page, "1440-project-dag");
  await page.reload();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page.getByRole("navigation", { name: "任务的两种看法" }).getByRole("link", { name: "依赖图" })).toHaveAttribute("aria-current", "page");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await navigation.getByRole("link", { name: "Agent", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Agent", exact: true, level: 1 })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/work_view=dag&project=algorithm_practice&task=305(?:&sel=305)?/);
  await page.goForward();
  await expect(page).toHaveURL(/v=agent/);
  await page.reload();
  await expect(page.locator(shell)).toBeVisible();
});

test("900px selected DAG and long CJK object/account labels stay within the desktop work bounds", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 664 });
  const data = structuredClone(m5SpacePageFixture);
  const project = data.projects[0]!.projects.find((item) => item.slug === "algorithm_practice")!;
  project.title = "超级个体上下文管理与动态规划训练长期项目—保留完整业务意图";
  await mockSpaceAuthorities(page, data);
  await page.route("**/v1/me", (route) => route.fulfill({ json: {
    login_required: true, authed: true, user: "founder",
    principal: { kind: "founder", id: "e2e", identity: { email: "long-context-owner@example.com", display_name: "超级个体上下文编译器的长期项目负责人" }, permissions: [] },
  } }));
  await page.goto(desktop("/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305"));
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "工作" })).toBeVisible();
  // The graph is the Task's second state: the tree beside it names the long project in full.
  await expect(page.getByRole("tree", { name: "工作" })).toContainText(project.title);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await screenshot(page, "900-project-dag-long-labels");
  const trigger = page.getByRole("button", { name: /long-context-owner@example.com.*账户菜单/ });
  await expect(trigger).toBeInViewport();
  await trigger.click();
  await expect(page.locator(".oc-account-menu__popover")).toBeInViewport();
  await screenshot(page, "900-long-account-menu");
});

test("an Agent's 归档方案 is approved from Review with the existing shared authority and keeps desktop context", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent&agent=agent-claude-studio"), { waitUntil: "domcontentloaded" });
  const card = page.locator('.oc-resource-review[data-kind="plan"]');
  await expect(card).toContainText("DP 复盘会话");
  await card.getByRole("button", { name: "同意" }).click();
  await expect(page.locator(".oc-agent-sessions li").first()).toContainText("已归档");
  await expect(page).toHaveURL(/surface=desktop|v=agent&agent=agent-claude-studio/);
  await screenshot(page, "1440-agent-session-archived");
});

test("程序访问 is the 已允许 list of Agent › 接入新 Agent: a line is revoked at once, nothing is issued", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=onboarding&connection_view=programs"));
  await expect(page).toHaveURL(/v=agent&agent_view=connect/);
  // 已允许的访问 is folded below the two connect steps.
  await page.getByText("已允许的访问").click();
  const allowed = page.getByRole("region", { name: "已允许" });
  await expect(allowed.getByText("studio-mac", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "添加程序访问" })).toHaveCount(0);
  await allowed.getByRole("button", { name: "撤销", exact: true }).click();
  await allowed.getByRole("button", { name: "确认撤销", exact: true }).click();
  await expect(allowed).toContainText("已撤销「studio-mac」，立即生效。");
  await expect(allowed.getByText("studio-mac", { exact: true })).toHaveCount(0);
});

test("palette keyboard, focus containment and persisted collapse do not change business routes", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  const trigger = page.locator("[data-desktop-command-trigger]");
  await trigger.focus();
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog", { name: "前往工作面" });
  const search = palette.getByRole("combobox");
  await expect(search).toBeFocused();
  // Sidebar destinations only: 依赖图 is a page tab of 工作 since round two (08-A7).
  await search.fill("定时");
  await expect(palette.getByRole("option")).toHaveCount(1);
  await screenshot(page, "palette");
  await page.keyboard.press("Escape");
  await expect(palette).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Meta+k");
  await expect(search).toBeFocused();
  await search.fill("自动化");
  await page.keyboard.press("ArrowDown");
  await expect(palette.getByRole("option").nth(1)).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("Tab");
  await expect(palette.locator(":focus")).toHaveCount(1);
  await search.focus();
  await search.fill("定时");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/automation_view=schedules/);
  await page.locator("[data-desktop-collapse]").click();
  await expect(page.locator(shell)).toHaveAttribute("data-sidebar-collapsed", "true");
  await expect.poll(async () => (await page.locator("[data-desktop-sidebar]").boundingBox())?.width).toBe(56);
  await screenshot(page, "collapsed");
  await page.reload();
  await expect(page.locator(shell)).toHaveAttribute("data-sidebar-collapsed", "true");
  await page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "Agent", exact: true }).click();
  await expect(page).toHaveURL(/v=agent/);
  await page.locator("[data-desktop-collapse]").click();
  // Agent has no sidebar children since round two (08-A7): the expanded sidebar is back to full width.
  await expect.poll(async () => (await page.locator("[data-desktop-sidebar]").boundingBox())?.width ?? 0).toBeGreaterThan(56);
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "Agent", exact: true })).toHaveAttribute("aria-current", "page");
});

test("detail split width survives reload after a keyboard resize", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  // 系统 › 架构 keeps a persistent detail split (Work moved onto the resource page in round one).
  await page.goto("/cockpit?v=system&system=architecture");
  const separator = page.getByRole("separator", { name: "调整详情分栏" });
  await expect(separator).toBeVisible();
  const detail = page.locator(".oc-floorplan__detail");
  const before = (await detail.boundingBox())!.width;
  await separator.focus(); await page.keyboard.press("ArrowLeft");
  await expect.poll(async () => (await detail.boundingBox())!.width).toBeGreaterThan(before + 1);
  const resized = (await detail.boundingBox())!.width;
  await page.reload();
  await expect(separator).toBeVisible();
  await expect.poll(async () => Math.abs((await detail.boundingBox())!.width - resized)).toBeLessThan(2);
});

test("top-right account opens downward with official native management, safe connection and scoped logout", async ({ page }) => {
  let logout = 0;
  await page.route("**/v1/auth/logout", (route) => { logout += 1; return route.fulfill({ json: { ok: true } }); });
  await page.setViewportSize({ width: 900, height: 664 });
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByRole("heading", { name: "Agent", exact: true, level: 1 })).toBeVisible();
  const trigger = page.getByRole("button", { name: /builder@example.com.*账户菜单/ });
  await trigger.click();
  const popover = page.locator(".oc-account-menu__popover");
  // The top right is the person only: the OC account and signing out.
  await expect(popover.getByRole("menuitem")).toHaveText([/用户中心/, /OC 账户 ↗/, "退出登录"]);
  await expect(page.getByRole("button", { name: "连接设置", exact: true })).toHaveCount(0);
  // The account sits in the header's top-right corner, outside the sidebar, and opens downward.
  await expect(page.locator("[data-desktop-header] [data-desktop-account]")).toHaveCount(1);
  await expect(page.locator("[data-desktop-sidebar] .oc-account-menu")).toHaveCount(0);
  const boxes = await Promise.all([page.locator(".oc-account-menu__trigger").boundingBox(), popover.boundingBox()]);
  expect(boxes[0]!.y).toBeLessThan(40);
  expect(boxes[0]!.x + boxes[0]!.width).toBeGreaterThan(900 - 24);
  expect(boxes[1]!.y).toBeGreaterThanOrEqual(boxes[0]!.y + boxes[0]!.height);
  await expect(popover).toBeInViewport();
  await screenshot(page, "900-account-menu");
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  // Without a native host, Account management opens the official site's Account page in a new window.
  await page.context().route("https://contextoctopus.example/**", (route) => route.fulfill({ contentType: "text/html", body: "<!doctype html><title>Official Account</title>" }));
  await trigger.click();
  const [account] = await Promise.all([page.waitForEvent("popup"), popover.getByRole("menuitem", { name: /OC 账户/ }).click()]);
  await account.waitForURL("https://contextoctopus.example/account");
  await account.close();
  await trigger.click();
  await popover.getByRole("menuitem", { name: "退出登录" }).click();
  // Signing out is confirmed by a sentence that names what it does and does not touch.
  const confirm = page.getByRole("alertdialog", { name: "在这台电脑上退出登录？" });
  await expect(confirm).toContainText("你的 OC 账户、其他设备和所有数据都不受影响");
  expect(logout).toBe(0);
  await confirm.getByRole("button", { name: "退出登录" }).click();
  await expect.poll(() => logout).toBe(1);
});

test("expired identity retains the desktop login return without mounting privileged business UI", async ({ page }) => {
  await page.route("**/v1/me", (route) => route.fulfill({ json: { login_required: true, authed: false, principal: null } }));
  await page.goto("/cockpit?v=agent&agent_view=connect&auth_error=sign_in_expired");
  await expect(page.locator(".oc-admission-gate")).toContainText("本次登录请求已经过期");
  const href = await page.getByRole("link", { name: "继续登录" }).getAttribute("href");
  expect(new URL(href!, "https://oc.example").searchParams.get("return_to")).toBe("/cockpit?v=agent&agent_view=connect");
  await expect(page.locator(shell)).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
});

test("retired execution links land on 自动化 › 执行 and never mount a provider frame", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305"));
  await expect(page).toHaveURL(/\/cockpit\?v=automation&automation_view=running/);
  await expect(page.getByRole("heading", { name: "执行", exact: true, level: 1 })).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
});

test("offline and an empty dispatch remain explicit and never masquerade as available Agents", async ({ page, context }) => {
  await mockDispatchApi(page, { ...structuredClone(m9DispatchFixture), held: [], agents: [] });
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByText("尚未接入 Agent", { exact: true })).toBeVisible();
  await page.goto(desktop("/cockpit?v=automation&automation_view=running"));
  await expect(page.getByText("现在没有 Agent 在做任务。", { exact: false })).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByRole("status").filter({ hasText: "当前离线，正在显示上次读取的内容。操作不会排队提交。" })).toBeVisible();
  // The offline notice never offers an inert reconnect control without a native connection screen.
  await expect(page.getByRole("button", { name: "检查连接" })).toHaveCount(0);
  await screenshot(page, "offline-dispatch-empty");
  await context.setOffline(false);
});

test("connection fault is not silently converted into a login gate and keeps safe recovery", async ({ page }) => {
  await page.route("**/v1/me", (route) => route.abort("failed"));
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByRole("heading", { name: "无法确认当前会话" })).toBeVisible();
  // Without a native host there is no connection screen; recovery is a reconnect on the same origin.
  await expect(page.getByRole("button", { name: "重新连接" })).toBeVisible();
  await expect(page.getByRole("button", { name: "连接设置" })).toHaveCount(0);
  await expect(page.locator(".oc-admission-gate")).toHaveCount(0);
});

test("desktop chrome and keyboard palette have no serious accessibility violations", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=agent"));
  await expect(page.getByRole("heading", { name: "Agent", exact: true, level: 1 })).toBeVisible();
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

test("外观 changes the palette of this device at once, keeps it after a reload, and the palette command switches it", async ({ page }) => {
  await page.goto(desktop("/cockpit?v=system&system=settings&settings_view=appearance"));
  const html = page.locator("html");
  // The default follows the system; the test browser is light, so 暖白.
  await expect(html).toHaveAttribute("data-oc-theme", "paper");
  const themes = page.getByRole("radiogroup", { name: "色调" });
  await expect(themes.getByRole("radio")).toHaveText(["暖白默认", "冷灰", "暖黑", "深海"]);
  await expect(themes.getByRole("radio", { name: /暖白/ })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("switch", { name: "跟随系统明暗" }).click();
  await themes.getByRole("radio", { name: "深海" }).click();
  await expect(html).toHaveAttribute("data-oc-theme", "abyss");
  await themes.getByRole("radio", { name: "深海" }).press("ArrowLeft");
  await expect(html).toHaveAttribute("data-oc-theme", "ink");
  await expect(themes.getByRole("radio", { name: "暖黑" })).toBeFocused();
  await page.reload();
  await expect(html).toHaveAttribute("data-oc-theme", "ink");
  await page.locator("[data-desktop-command-trigger]").focus();
  await page.keyboard.press("Control+k");
  const search = page.getByRole("dialog", { name: "前往工作面" }).getByRole("combobox");
  await search.fill("色调：冷灰");
  await page.keyboard.press("Enter");
  await expect(html).toHaveAttribute("data-oc-theme", "cool");
  await expect(page).toHaveURL(/settings_view=appearance/);
});
