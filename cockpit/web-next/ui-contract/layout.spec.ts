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
  await expect(navigation.getByRole("link", { name: /目标/ })).toBeVisible();
  await expect(navigation.getByRole("link", { name: /项目/ })).toHaveAttribute("aria-current", "page");
  await expect(navigation.locator(".oc-application-navigation__sections small")).toHaveCount(0);
  await navigation.getByRole("link", { name: /团队/ }).click();

  const tertiary = page.getByRole("navigation", { name: "团队工作面" });
  await expect(tertiary).toBeVisible();
  const tabs = tertiary.getByRole("link");
  await expect(tabs).toHaveCount(4);
  const boxes = await tabs.evaluateAll((links) => links.map((link) => link.getBoundingClientRect().top));
  expect(new Set(boxes.map(Math.round)).size).toBe(1);
  await expect.poll(async () => Math.round((await tertiary.boundingBox())?.height ?? 0)).toBe(48);
  await expect(tabs.nth(0)).toHaveText("能力全景");
  await expect(tabs.nth(3)).toHaveText("任务");
  await capture(page, "team-desktop");
});

test("Space and Knowledge keep the requested second-level information architecture", async ({ page }) => {
  test.slow();
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await page.goto("/?v=map&kind=tasks");
  await expect(navigation.locator("li[data-current=true] .oc-application-navigation__sections a")).toHaveText(["目标", "项目", "任务", "团队", "架构"]);
  await expect(navigation.getByRole("link", { name: "任务" })).toHaveAttribute("aria-current", "page");
  const taskTabs = page.getByRole("navigation", { name: "任务工作视角" });
  await expect(taskTabs.getByRole("link")).toHaveText(["任务看板", "执行 DAG"]);
  await expect(taskTabs.getByRole("link", { name: "任务看板" })).toHaveAttribute("aria-current", "page");
  await capture(page, "task-board-desktop");
  await page.getByRole("button", { name: /DP 状态定义复盘/ }).click();
  await page.getByRole("button", { name: /进入执行 DAG/ }).click();
  await expect(page).toHaveURL(/task_view=dag&project=algorithm_practice&task=305.*task_scope=all/);
  await expect(page.locator('.oc-floorplan[data-floorplan="F7-graph-object-detail"]')).toBeVisible();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
  await expect(taskTabs.getByRole("link", { name: "执行 DAG" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("ATTEMPT / SESSION")).toBeVisible();
  await capture(page, "task-dag-desktop");
  await taskTabs.getByRole("link", { name: "任务看板" }).click();
  await expect(page).toHaveURL(/kind=tasks&task_view=board&task=305&task_project=algorithm_practice/);
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305");
  await page.getByRole("button", { name: /进入执行 DAG/ }).click();
  await expect(page).toHaveURL(/task_scope=project%3Aalgorithm_practice/);
  await page.getByRole("link", { name: "返回任务看板" }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305/);
  await page.goto("/?v=memory&memory_view=long-term");
  await expect(navigation.getByRole("link", { name: "记忆" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { level: 1, name: "长期记忆" })).toBeVisible();
  const memoryOrder = await page.locator(".oc-floorplan").evaluate((floorplan) => [...floorplan.children].map((child) => child.className));
  expect(memoryOrder.indexOf("oc-floorplan__identity")).toBeLessThan(memoryOrder.indexOf("oc-floorplan__tertiary-navigation"));
  expect(memoryOrder.indexOf("oc-floorplan__tertiary-navigation")).toBeLessThan(memoryOrder.indexOf("oc-floorplan__canvas"));
  await page.goto("/?v=map&kind=architecture");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveCount(0);
  await page.goto("/?v=memory");
  await expect(navigation.locator("li[data-current=true] .oc-application-navigation__sections a")).toHaveText(["记忆", "笔记"]);
  await expect(navigation.getByRole("link", { name: "记忆" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { level: 1, name: "资料库" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "记忆工作视角" }).getByRole("link")).toHaveText(["资料库", "长期记忆", "任务记录"]);
  const filesOrder = await page.locator(".oc-floorplan").evaluate((floorplan) => [...floorplan.children].map((child) => child.className));
  expect(filesOrder.indexOf("oc-floorplan__identity")).toBeLessThan(filesOrder.indexOf("oc-floorplan__toolbar"));
  expect(filesOrder.indexOf("oc-floorplan__toolbar")).toBeLessThan(filesOrder.indexOf("oc-floorplan__canvas"));
  await page.goto("/?v=onboarding&system=infra");
  await expect(navigation.getByRole("link", { name: "基础设施" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link", { name: "架构" })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: "信息集成" })).toBeVisible();
});

test("Desk uses the same index-reader proportions as Notebook", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const proportions = async () => {
    const [index, reader] = await Promise.all([
      page.locator(".oc-floorplan__secondary").boundingBox(),
      page.locator(".oc-floorplan__primary").boundingBox(),
    ]);
    expect(index).not.toBeNull();
    expect(reader).not.toBeNull();
    return { index: Math.round(index!.width), reader: Math.round(reader!.width) };
  };

  await page.goto("/?v=memory&knowledge=notebook&notebook=source&note=inbox%2Fdp-review.md");
  await expect(page.getByRole("heading", { level: 1, name: "人的笔记" })).toBeVisible();
  const notebookOrder = await page.locator(".oc-floorplan").evaluate((floorplan) => [...floorplan.children].map((child) => child.className));
  expect(notebookOrder.indexOf("oc-floorplan__identity")).toBeLessThan(notebookOrder.indexOf("oc-floorplan__tertiary-navigation"));
  expect(notebookOrder.indexOf("oc-floorplan__tertiary-navigation")).toBeLessThan(notebookOrder.indexOf("oc-floorplan__canvas"));
  const notebook = await proportions();
  await page.goto("/?v=memory&desk_path=inbox%2Fbrief.txt");
  const desk = await proportions();

  expect(desk).toEqual(notebook);
  await expect(page.getByRole("complementary", { name: "详情", exact: true })).toHaveCount(0);
  await capture(page, "desk-index-reader");
});

test("mobile Team keeps the selected graph node detail in the reading flow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=map&kind=team&team_node=role%3Ateam%252Foperator");
  const detail = page.getByRole("complementary", { name: "operator 节点详情" });
  await expect(detail).toBeVisible();
  await expect(detail.getByRole("button", { name: "打开 Role 对象详情 →" })).toBeVisible();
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

test("Goal areas are the level-three authority index in declared order", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=map&kind=goals");
  const tabs = page.getByRole("navigation", { name: "目标领域" }).getByRole("link");
  await expect(tabs).toHaveCount(1);
  await expect(tabs).toHaveText(["学习"]);
  await expect(tabs.locator("small")).toHaveCount(0);
  await expect(page.getByText("实际份额")).toBeVisible();
  await expect(page.getByText("cards-only").first()).toBeVisible();
  await capture(page, "goals-desktop");
});

test("object headers return to their semantic parent and preserve index context", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/?v=map&kind=projects&q=algorithm");
  await expect(page.getByRole("link", { name: "返回项目" })).toHaveCount(0);
  const project = page.getByRole("link", { name: /algorithm_practice/ });
  await project.click();

  const back = page.getByRole("link", { name: "返回项目" });
  await expect(back).toHaveAttribute("href", "/?v=map&kind=projects&q=algorithm");
  await expect.poll(async () => Math.round((await back.boundingBox())?.width ?? 0)).toBe(36);
  await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "意图" }).click();
  await expect(back).toHaveAttribute("href", "/?v=map&kind=projects&q=algorithm");
  await capture(page, "project-object-semantic-back");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "project-object-semantic-back-mobile");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await back.click();
  await expect(page).toHaveURL(/\?v=map&kind=projects&q=algorithm$/);
  await expect(project).toBeFocused();

  await page.goto("/?v=map&kind=goals&area=learning&q=%E7%AE%97%E6%B3%95&f=active");
  const goal = page.getByRole("link", { name: /算法推导流畅度/ });
  await goal.click();
  const goalBack = page.getByRole("link", { name: "返回目标" });
  await expect(goalBack).toHaveAttribute("href", "/?v=map&kind=goals&area=learning&q=%E7%AE%97%E6%B3%95&f=active");
  await goalBack.click();
  await expect(page).toHaveURL(/kind=goals&area=learning&q=%E7%AE%97%E6%B3%95&f=active$/);
  await expect(goal).toBeFocused();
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

test("Team and Architecture retain persistent split detail for continuous graph and tree inspection", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  for (const href of ["/?v=map&kind=team", "/?v=map&kind=architecture"]) {
    await page.goto(href);
    const floorplan = page.locator(".oc-floorplan");
    await expect(floorplan).toHaveAttribute("data-detail-open", "true");
    await expect(floorplan).toHaveAttribute("data-detail-presentation", "split");
    await expect(page.getByRole("complementary", { name: "详情", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "关闭详情" })).toHaveCount(0);
  }
});

test("desktop business tree scrolls independently while the OC version stays fixed", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 560 });
  await page.goto("/?v=map&kind=team");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["工作台", "知识", "系统"]) {
    await navigation.getByRole("button", { name: `展开${label}` }).click();
  }
  const scroll = page.locator(".oc-application-navigation__scroll");
  await expect.poll(() => scroll.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  const [navigationBox, versionBox] = await Promise.all([navigation.boundingBox(), page.locator(".oc-application-navigation__version").boundingBox()]);
  expect(navigationBox).not.toBeNull(); expect(versionBox).not.toBeNull();
  expect(Math.round(versionBox!.y + versionBox!.height)).toBe(Math.round(navigationBox!.y + navigationBox!.height));
  await expect(page.getByText("v2.3.0", { exact: true })).toBeVisible();
});
