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
  // The page has no title row: the name is the breadcrumb, the summary follows it in the top bar.
  expect(await identity.evaluate((element) => getComputedStyle(element).position)).toBe("absolute");
  await expect(page.getByRole("navigation", { name: "工作面路径" })).toContainText("中控");
  await expect(page.locator(".oc-system-top-bar #oc-page-summary")).not.toBeEmpty();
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

test("团队 has no sub-items; the collection fills the middle and one member narrows it", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await navigation.getByRole("link", { name: "团队", exact: true }).click();
  await expect(navigation.getByRole("link", { name: "团队", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "角色与能力" })).toHaveCount(0);
  const region = page.locator('.oc-resource-page[data-module="team"]');
  await expect(region).toHaveAttribute("data-detail", "false");
  await capture(page, "team-collection-desktop");
  await page.locator('.oc-collection [data-member-row="operator"]').click();
  await expect(region).toHaveAttribute("data-detail", "true");
  // The detail state: a real back arrow to the collection above the member tree.
  await expect(page.getByRole("link", { name: "返回全部团队" })).toBeVisible();
  await expect(page.getByRole("tree", { name: "团队成员" }).getByRole("treeitem", { name: /operator/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("heading", { level: 1, name: "operator" })).toBeVisible();
  await capture(page, "team-object-desktop");
});

test("navigation is Agent · 项目 · 团队 · 工作 · 自动化 · 主机 and Work owns board and graph", async ({ page }) => {
  test.slow();
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await page.goto("/cockpit?v=work&project=algorithm_practice");
  await expect(navigation.locator(".oc-application-navigation__domains > li > .oc-application-navigation__domain-row > a > span:first-of-type")).toHaveText(["Agent", "项目", "团队", "工作", "自动化", "主机"]);
  // 工作 has no sidebar children (08-A7) and no page tabs: the board is its one first screen.
  await expect(navigation.locator('.oc-application-navigation__sections[data-depth="1"] > li > .oc-application-navigation__section-row > a')).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "工作视图" })).toHaveCount(0);
  const taskStates = page.getByRole("navigation", { name: "任务的两种看法" });
  await capture(page, "task-board-desktop");
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await expect(page.locator('.oc-resource-page[data-module="work"]')).toHaveAttribute("data-detail", "true");
  // The tree's bar says only 返回; its accessible name says where to.
  await expect(page.getByRole("link", { name: "返回看板" })).toHaveText("返回");
  await expect(page.getByText("AGENT 执行", { exact: true })).toBeVisible();
  await capture(page, "task-object-desktop");
  // The graph is the opened Task's second state: the tree stays, the main region's bar switches.
  await expect(taskStates.getByRole("link", { name: "详情" })).toHaveAttribute("aria-current", "page");
  await taskStates.getByRole("link", { name: "依赖图" }).click();
  await expect(page).toHaveURL(/v=work&work_view=dag&project=algorithm_practice&task=305$/);
  await expect(page.locator('.oc-resource-page[data-module="work"]')).toHaveAttribute("data-detail", "true");
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(taskStates.getByRole("link", { name: "依赖图" })).toHaveAttribute("aria-current", "page");
  await capture(page, "task-dag-desktop");
  await taskStates.getByRole("link", { name: "详情" }).click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice&task=305/);
  await page.goto("/cockpit?v=system&system=architecture");
  // 主机 is 概览 · 文件 · 成员 · 运行状态, with no 设置 layer; 架构 is a tab of 运行状态.
  await expect(navigation.getByRole("link", { name: "运行状态" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "文件" })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "成员" })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "设置" })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "信息集成" })).toHaveCount(0);
});

/** Every action reachable on the ribbon: shown on the band, or inside a group's 更多 or collapsed-group flyout. */
async function reachableActions(page: Page): Promise<string[]> {
  const ribbon = page.getByRole("toolbar", { name: "功能区" });
  const found = new Set(await ribbon.locator("[data-action]").evaluateAll((items) =>
    items.filter((item) => (item as HTMLElement).getClientRects().length > 0).map((item) => item.getAttribute("data-action") ?? "")));
  // Real openers only: the ribbon's offscreen measuring copies are not controls.
  const openers = ribbon.locator(".oc-ribbon__group .oc-ribbon__more, .oc-ribbon__group button.oc-ribbon__group-button");
  for (let index = 0; index < await openers.count(); index += 1) {
    await openers.nth(index).click();
    const flyout = page.locator(".oc-ribbon-flyout");
    await expect(flyout).toBeVisible();
    for (const ref of await flyout.locator("[data-action]").evaluateAll((items) => items.map((item) => item.getAttribute("data-action") ?? ""))) found.add(ref);
    await page.keyboard.press("Escape");
    await expect(flyout).toHaveCount(0);
  }
  return [...found].sort();
}

for (const width of [1440, 1000, 760]) {
  test(`at ${width}px the ribbon keeps its three rows and never scrolls; nothing is lost when it narrows`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
    await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
    const ribbon = page.getByRole("toolbar", { name: "功能区" });
    await expect(ribbon.locator('[data-action="project/organize"], .oc-ribbon__group-button').first()).toBeVisible();
    // The band keeps its height at every width and holds exactly what it shows.
    await expect.poll(async () => Math.round((await ribbon.boundingBox())?.height ?? 0)).toBe(108);
    await expect.poll(() => ribbon.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(0);
    // Every action of the opened project stays one or two clicks away.
    expect(await reachableActions(page)).toEqual([
      "project/archive", "project/create-sub", "project/distill", "project/edit", "project/history", "project/merge", "project/move",
      "project/new-page", "project/organize", "project/pause", "project/plan", "project/save", "project/trash", "project/upload", "project/use",
    ]);
    if (width >= 1440) {
      // Wide enough: nothing is folded away and New keeps its large 记下对话.
      await expect(ribbon.locator(".oc-ribbon__group .oc-ribbon__more, .oc-ribbon__group button.oc-ribbon__group-button")).toHaveCount(0);
      await expect(ribbon.locator('[data-action="project/save"]')).toHaveAttribute("data-size", "big");
    } else {
      // Narrow: Use and New give way last (spec 9.10).
      await expect(ribbon.locator('.oc-ribbon__group[data-group="new"]')).not.toHaveAttribute("data-collapsed", "true");
    }
    await capture(page, `ribbon-${width}`);
  });
}

test("Project page: the collection fills the middle, an object narrows it and the rail stays", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects");
  await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
  const region = page.locator(".oc-resource-page[data-module=\"project\"]");
  await expect(region).toHaveAttribute("data-detail", "false");
  const collectionRibbon = page.getByRole("toolbar", { name: "功能区" });
  await expect(collectionRibbon).toHaveAttribute("data-compact", "true");
  await expect.poll(async () => Math.round((await collectionRibbon.boundingBox())?.height ?? 0)).toBe(58);
  // The first screen is a card wall without a search box (spec 6.3).
  await expect(page.getByRole("list", { name: "全部项目" })).toBeVisible();
  await expect(page.locator('.oc-resource-page input[type="search"]')).toHaveCount(0);
  await expect(page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: /新建项目/ })).toBeVisible();
  await expect(page.getByRole("complementary", { name: "改动记录与待决定" })).toBeVisible();
  await capture(page, "project-collection-desktop");

  await page.locator('.oc-collection [data-project-row="algorithm_practice"]').click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(region).toHaveAttribute("data-detail", "true");
  // The ribbon now holds the object's actions; the collection's 新建项目 is gone, not greyed.
  const ribbon = page.getByRole("toolbar", { name: "功能区" });
  await expect(ribbon).not.toHaveAttribute("data-compact");
  await expect.poll(async () => Math.round((await ribbon.boundingBox())?.height ?? 0)).toBe(108);
  await expect(ribbon.getByRole("button", { name: /新建项目/ })).toHaveCount(0);
  await expect(ribbon.getByRole("button", { name: /新建一页/ })).toBeVisible();
  await expect(page.getByRole("tree", { name: "项目目录" })).toBeVisible();
  // One tree: the project hierarchy with the opened project's 概况 and folders in it; no 「全部项目」 row.
  await expect(page.getByRole("tree", { name: "项目目录" }).getByRole("treeitem", { name: "概况" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tree", { name: "项目目录" }).getByRole("treeitem", { name: /全部项目/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "返回全部项目" })).toBeVisible();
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
  await expect(page.getByRole("link", { name: "进行中 — · 卡住 — · 可以开始 — · 待办 —" })).toBeVisible();
  await expect(page.locator('.oc-explorer [data-resource-path="resources/memory.md"]')).toBeVisible();
});

test("the retired Work project-automation link opens that project's resources folder", async ({ page }) => {
  await page.goto("/cockpit?v=work&work_view=automation&project=algorithm_practice");
  await expect(page).toHaveURL(/\/cockpit\?v=projects&obj=project%3Aalgorithm_practice&path=resources$/);
  await expect(page.getByRole("navigation", { name: "工作视图" })).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
});

test("a retired project DAG link opens that Task's detail", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=tasks&task_view=dag&project=algorithm_practice&task=305&sel=305");
  await expect(page).toHaveURL(/\/cockpit\?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305$/);
  await expect(page.getByRole("heading", { level: 1, name: "DP 状态定义复盘" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "任务的两种看法" }).getByRole("link", { name: "详情" })).toHaveAttribute("aria-current", "page");
});

test("mobile Team keeps the selected member in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=team&obj=role%3Aoperator");
  await expect(page.getByRole("heading", { level: 1, name: "operator" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-member-mobile");
});

test("compact shell opens the same business tree as a modal sheet", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=team");
  await page.getByRole("button", { name: "展开业务导航" }).click();
  const sheet = page.getByRole("dialog", { name: "业务导航" });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("link", { name: "团队", exact: true })).toHaveAttribute("aria-current", "page");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "team-mobile-navigation");
});

test("Project hierarchy and tags replace Goal and Area navigation", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects");
  // Both projects are cards; a child names its parent.
  await expect(page.locator(".oc-collection [data-project-row]")).toHaveCount(2);
  await expect(page.locator('.oc-collection [data-project-row="algorithm_practice"]')).toContainText("学习 ›");
  // The hierarchy itself is the explorer's tree.
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  const tree = page.getByRole("tree", { name: "项目目录" });
  await expect(tree.getByRole("treeitem", { name: /学习/ }).first()).toHaveAttribute("aria-level", "1");
  await expect(tree.getByRole("treeitem", { name: /algorithm_practice/ })).toHaveAttribute("aria-level", "2");
  await page.goto("/cockpit?v=projects&tag=knowledge");
  await expect(page.getByRole("combobox", { name: "标签" })).toContainText("knowledge");
  await expect(page.locator(".oc-collection [data-project-row]")).toHaveCount(1);
  await expect(page.locator(".oc-collection [data-project-row]")).toContainText("algorithm_practice");
  await capture(page, "project-tree-desktop");
});

test("an opened project returns to the collection with its tag filter", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=projects&tag=knowledge");
  await page.locator('.oc-collection [data-project-row="algorithm_practice"]').click();
  await expect(page).toHaveURL(/\?v=projects&tag=knowledge&obj=project%3Aalgorithm_practice$/);
  await page.getByRole("link", { name: "返回全部项目" }).click();
  await expect(page).toHaveURL(/\?v=projects&tag=knowledge$/);
  await expect(page.locator(".oc-collection [data-project-row]")).toHaveCount(1);
  // Back on the first screen, the card that was opened has focus again (spec 4.3).
  await expect(page.locator('.oc-collection [data-project-row="algorithm_practice"]')).toBeFocused();
});

test("自动化 › 执行 and Infra expose stable focused work modes", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=automation&automation_view=running");
  // The sidebar lists 自动化's pages; the page does not repeat them as tabs while the sidebar shows.
  const runtime = page.getByRole("navigation", { name: "业务导航" });
  await expect(runtime.getByRole("link", { name: "执行" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator('.oc-page-tabs[data-navigation-level="domain"]')).toBeHidden();
  await expect(page.locator(".oc-running-row").filter({ hasText: "任务 #305" })).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "agent-dispatch-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await capture(page, "agent-dispatch-mobile");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=automation&automation_view=schedules");
  await expect(page.getByRole("navigation", { name: "自动化类型" })).toHaveCount(0);
  await expect(page.getByText("跑在 Agent 自己那边，OC 只显示")).toBeVisible();
});

test("Agent owns connections while System keeps access and diagnosis", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=agent");
  // Agent now keeps the same collection → object information architecture as the other resources.
  await expect(page.getByRole("list", { name: "全部 Agent" })).toBeVisible();
  await expect(page.locator('[data-agent-row="agent-claude-studio"]')).toBeVisible();
  await expect(page.getByRole("toolbar", { name: "功能区" })).toHaveAttribute("data-compact", "true");
  // 接入 Agent is its own action, a dialog over the page, not a second view of it.
  await expect(page.getByRole("navigation", { name: "Agent 视图" })).toHaveCount(0);
  await page.goto("/cockpit?v=agent&agent_view=connect");
  const connect = page.getByRole("dialog", { name: "接入 Agent" }).getByRole("article", { name: "接入 Agent" });
  await expect(connect).toBeVisible();
  // With no announced public origin, the setup contract is the OC origin this browser is talking to.
  await expect(connect).toContainText(`${new URL(page.url()).origin}/mcp`);
  await expect(connect.locator(".oc-connect__at")).toContainText(new URL(page.url()).origin);
  await expect(page.locator('a[href*="oc.enjoyapier.cloud/setup"]')).toHaveCount(0);

  // The old 系统 › 设置 address lands on 主机 › 概览; 成员 is its own page in the sidebar.
  await page.goto("/cockpit?v=system&system=settings");
  await expect(page).toHaveURL(/\/cockpit\?v=system$/);
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "成员" })).toHaveAttribute(
    "href", "/cockpit?v=system&system=members",
  );

  await page.setViewportSize({ width: 390, height: 844 });
  // 程序访问 became Agent › 接入新 Agent's 已允许 list (08-C6).
  await page.goto("/cockpit?v=onboarding&connection_view=programs");
  await expect(page).toHaveURL(/v=agent&agent_view=connect/);
  // 已允许的访问 is folded below the two steps; opening it shows the list.
  await page.getByText("已允许的访问").click();
  await expect(page.getByRole("heading", { name: "已允许" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  await page.goto("/cockpit?v=onboarding&connection_view=external-tools");
  await expect(page).toHaveURL(/\?v=system$/);

  await page.goto("/cockpit?v=system&system=health&health_view=connections");
  await expect(page).toHaveURL(/system=health$/);
  // One row of tabs (健康 · 架构); 数据源 and 存储 are a switch in the operations row.
  await expect(page.getByRole("navigation", { name: "运行状态", exact: true }).getByRole("link")).toHaveText(["健康", "架构"]);
  await expect(page.getByRole("group", { name: "看哪一类" }).getByRole("button")).toHaveText(["数据源", "存储"]);
});

test("optional receipt detail opens as a dismissible drawer without reserving workspace width", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=system&system=health&health_view=storage");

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

test("Team uses the resource page while Architecture retains persistent split inspection", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/cockpit?v=team");
  await expect(page.locator('.oc-resource-page[data-module="team"]')).toBeVisible();
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toHaveCount(0);

  await page.goto("/cockpit?v=system&system=architecture");
  const floorplan = page.locator(".oc-floorplan");
  await expect(floorplan).toHaveAttribute("data-detail-open", "true");
  await expect(floorplan).toHaveAttribute("data-detail-presentation", "split");
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
});

test("desktop business tree scrolls independently while the OC version stays fixed", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 420 });
  await page.goto("/cockpit?v=team");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["自动化", "主机"]) {
    await navigation.getByRole("button", { name: `展开${label}` }).click();
  }
  const scroll = page.locator(".oc-application-navigation__scroll");
  await expect.poll(() => scroll.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  const [navigationBox, versionBox] = await Promise.all([navigation.boundingBox(), page.locator(".oc-application-navigation__version").boundingBox()]);
  expect(navigationBox).not.toBeNull(); expect(versionBox).not.toBeNull();
  expect(Math.round(versionBox!.y + versionBox!.height)).toBe(Math.round(navigationBox!.y + navigationBox!.height));
  await expect(page.getByText("版本 v2.3.0", { exact: true })).toBeVisible();
});
