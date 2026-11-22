import { expect, test, type Locator } from "@playwright/test";
import { m5SpacePageFixture, m8RoleMapFixture, managedM8TeamTree, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi, mockSpaceAuthorities, spaceAuthorityFixture } from "./fixtures";

async function expectTouchTarget(locator: Locator) {
  await expect(locator).toBeVisible();
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width).toBeGreaterThanOrEqual(44);
  expect(box!.height).toBeGreaterThanOrEqual(44);
}

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9AgentApi(page);
});

test("Workspace keeps browser use and links Account settings to the official website", async ({ page }) => {
  await page.goto("/cockpit");
  await expect(page.getByRole("link", { name: "ContextOctopus 首页" })).toHaveAttribute("href", "/cockpit");
  await page.getByRole("button", { name: /builder@example.com.*账户菜单/ }).click();
  await expect(page.getByRole("menuitem", { name: "账户与设置", exact: true })).toHaveAttribute("href", "https://contextoctopus.example/account");
});

test("legacy Account entry paths hand off to the official website and preserve intent", async ({ page }) => {
  await page.route("https://contextoctopus.example/**", (route) => route.fulfill({ contentType: "text/html", body: "<!doctype html><title>Official Account</title><h1>Official Account</h1>" }));
  await page.goto("/app?intent=create-cockpit");
  await expect(page).toHaveURL("https://contextoctopus.example/account?intent=create-cockpit");
  await expect(page.getByRole("heading", { name: "Official Account" })).toBeVisible();
});

test("the shell lists Agent · 项目 · 团队 · 工作 · 自动化 · 系统 and opens on 项目", async ({ page }) => {
  await page.goto("/cockpit");
  const global = page.getByRole("navigation", { name: "业务导航" });
  await expect(global.locator(".oc-application-navigation__domain-row > a > span:first-of-type")).toHaveText(["Agent", "项目", "团队", "工作", "自动化", "系统"]);
  await expect(global.getByRole("link", { name: /消息|工作台/ })).toHaveCount(0);
  // 项目 is the home.
  await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
  await global.getByRole("button", { name: "展开系统" }).click();
  expect(await global.locator(".oc-application-navigation__sections").first().getByRole("link").allTextContents()).toEqual(["接入与权限", "信息集成", "健康", "基础设施", "文件", "架构"]);
  await global.getByRole("button", { name: "展开工作" }).click();
  expect(await global.locator("li", { has: page.getByRole("link", { name: "工作", exact: true }) }).locator(".oc-application-navigation__sections a").allTextContents()).toEqual(["看板", "依赖图"]);
  await global.getByRole("link", { name: "自动化", exact: true }).click();
  await expect(page).toHaveURL(/\?v=automation$/);
  await expect(page.getByRole("heading", { level: 1, name: "中控" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "自动化", exact: true }).getByRole("link")).toHaveText(["中控", /^消息/, "执行", "定时"]);
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
});

test("the navigation marks what waits for the person and what an Agent changed", async ({ page }) => {
  await page.goto("/cockpit?v=team");
  const global = page.getByRole("navigation", { name: "业务导航" });
  // One system alert waits for the person; an Agent changed a project they have not opened.
  const row = (id: string) => global.locator(".oc-application-navigation__domain-row", { has: page.locator(`[data-navigation-id="${id}"]`) });
  await expect(row("system").locator(".oc-attention-mark")).toHaveText("1");
  await expect(row("projects").locator('.oc-attention-mark[data-kind="dot"]')).toBeVisible();
  await expect(row("work").locator(".oc-attention-mark")).toHaveCount(0);
  // The mark sits beside the link, so the link keeps its exact name.
  await expect(global.getByRole("link", { name: "项目", exact: true })).toBeVisible();
  const bell = page.getByRole("button", { name: "1 件事等你处理" });
  await bell.click();
  await expect(page.getByRole("link", { name: /决定是否调整动态规划训练配比/ })).toBeVisible();
  await page.getByRole("link", { name: "查看全部消息 →" }).click();
  await expect(page).toHaveURL(/v=automation&automation_view=messages$/);
});

test("自动化 › 中控 names a router in three steps and saves its definition as versions", async ({ page }) => {
  const posts: Array<{ path: string; body: unknown }> = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (request.method() === "POST" && url.pathname.startsWith("/v1/automation/")) posts.push({ path: url.pathname, body: request.postDataJSON() });
  });
  await page.goto("/cockpit?v=automation");
  await expect(page.getByRole("heading", { level: 2, name: "三步设好中控" })).toBeVisible();
  await expect(page.getByText("请用 OC 的 automation/router 开始替我值守。")).toBeVisible();
  await page.locator(".oc-hub-candidates li").filter({ hasText: "Muse" }).getByRole("button", { name: "设为中控" }).click();
  await expect(page.getByText("已把 Muse 设为中控，它还没来过。")).toBeVisible();
  expect(posts[0]).toEqual({ path: "/v1/automation/seat", body: { client_id: "oc-hand-muse", label: "Muse", agent: "muse" } });
  // The definition: nothing to save until something changes; a save makes version 1.
  await expect(page.getByRole("button", { name: "保存", exact: true })).toHaveCount(0);
  await page.getByLabel("方向").fill("这周只做官网改版。");
  await page.getByRole("radio", { name: /先问我/ }).check();
  await page.getByRole("button", { name: "保存", exact: true }).click();
  await expect(page.getByText(/第 1 版/).first()).toBeVisible();
  const saved = posts.find((post) => post.path === "/v1/automation/definition")?.body as Record<string, unknown>;
  expect(saved).toMatchObject({ base_version: 0, direction: "这周只做官网改版。", autonomy: "ask" });
  await page.getByRole("button", { name: "暂停值守" }).click();
  await expect(page.getByText("值守已暂停。现在所有事都直接通知你。")).toBeVisible();
  await page.getByRole("button", { name: "取消中控", exact: true }).click();
  await page.getByRole("button", { name: "确认取消中控" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "三步设好中控" })).toBeVisible();
});

test("installed local OC explains that its address is loopback-only", async ({ page }) => {
  await page.unroute("**/v1/system/address");
  await page.route("**/v1/system/address", (route) => route.fulfill({ json: {
    schema: "oc.instance-address/1", managed: true, placement: "local",
    public_host: "127.0.0.1", address_kind: "ip", origin: "http://127.0.0.1:8000",
    pending_host: null,
    certificate: null, last_change: null, can_change: false,
  } }));

  await page.goto("/cockpit?v=onboarding&connection_view=address");
  await expect(page.getByRole("heading", { name: "这是本地版" })).toBeVisible();
  await expect(page.getByText("OC 只在这台电脑上运行")).toBeVisible();
  await expect(page.getByText("http://127.0.0.1:8000", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "查看服务器安装方法" })).toHaveAttribute("href", "https://oc.enjoyapier.cloud/#linux-headless");
  await expect(page.getByRole("textbox", { name: "换成新的地址" })).toHaveCount(0);
});

test("private-cloud OC exposes its public address and confirms an administrator change", async ({ page }) => {
  const current = {
    schema: "oc.instance-address/1", managed: true, placement: "private-cloud",
    public_host: "203.0.113.10", address_kind: "ip", origin: "https://203.0.113.10",
    pending_host: null,
    certificate: { valid: true, not_after: "2027-02-01T00:00:00Z", issuer: "Let's Encrypt" },
    last_change: null, can_change: true,
  } as const;
  let requested: Record<string, unknown> | null = null;
  await page.unroute("**/v1/system/address");
  await page.route("**/v1/system/address", async (route) => {
    if (route.request().method() === "POST") {
      requested = route.request().postDataJSON() as Record<string, unknown>;
      return route.fulfill({ json: { ...current, public_host: "oc.example.com", address_kind: "domain", origin: "https://oc.example.com", pending_host: "oc.example.com", changed: true } });
    }
    return route.fulfill({ json: current });
  });

  await page.goto("/cockpit?v=onboarding&connection_view=address");
  await expect(page.getByRole("heading", { name: "你的 OC 在这个地址" })).toBeVisible();
  await expect(page.getByText("https://203.0.113.10", { exact: true })).toBeVisible();
  await expect(page.getByText("Workbench", { exact: true })).toHaveCount(0);
  await expect(page.getByText(/有效，到期时间.*Let's Encrypt/)).toBeVisible();

  await page.getByRole("textbox", { name: "换成新的地址" }).fill("oc.example.com");
  await page.getByRole("button", { name: "更换地址" }).click();
  const confirmation = page.getByRole("alertdialog", { name: "确认更换访问地址" });
  await expect(confirmation).toContainText("把访问地址换成 oc.example.com？");
  await confirmation.getByRole("button", { name: "确认更换" }).click();
  await expect(page.getByRole("heading", { name: "OC 正在换到新地址" })).toBeVisible();
  await expect(page.getByRole("link", { name: "https://oc.example.com" })).toBeVisible();
  expect(requested).toEqual({ public_host: "oc.example.com" });
});

test("private-cloud OC requests a signed update without another sudo step", async ({ page }) => {
  let posts = 0;
  const idle = {
    schema: "oc.instance-update/1", managed: true, automatic: true,
    current_release: "0.4.19-abcdefabcdef", current_version: "0.4.19",
    phase: "idle", can_update: true,
  } as const;
  await page.unroute("**/v1/system/update");
  await page.route("**/v1/system/update", async (route) => {
    if (route.request().method() === "POST") {
      posts += 1;
      return route.fulfill({ json: { ...idle, phase: "requested", requested: true } });
    }
    return route.fulfill({ json: idle });
  });

  await page.goto("/cockpit?v=onboarding&connection_view=update");
  await expect(page.getByRole("heading", { name: "云端 OC 自动保持最新" })).toBeVisible();
  await expect(page.getByRole("region", { name: "版本更新" })).toContainText("OC 0.4.19");
  await expect(page.getByText("已开启 · 每 6 小时（错峰执行）", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "立即检查并更新" }).click();
  await expect(page.getByText("已提交，系统即将开始检查。", { exact: true })).toBeVisible();
  expect(posts).toBe(1);
});

test("M6 mobile notification enrollment is user-triggered and revocable per device", async ({ page }) => {
  await page.addInitScript(() => {
    const originalMatchMedia = window.matchMedia.bind(window);
    window.matchMedia = (query: string) => query === "(display-mode: standalone)"
      ? { matches: true, media: query, onchange: null, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent: () => true } as MediaQueryList
      : originalMatchMedia(query);
    const subscription = {
      endpoint: "https://web.push.apple.com/QPUSH/browser",
      toJSON: () => ({ endpoint: "https://web.push.apple.com/QPUSH/browser", keys: { p256dh: "p256dh", auth: "auth" } }),
      unsubscribe: async () => { (window as typeof window & { __pushUnsubscribed?: boolean }).__pushUnsubscribed = true; return true; },
    };
    let current: typeof subscription | null = null;
    const manager = {
      getSubscription: async () => current,
      subscribe: async () => { (window as typeof window & { __pushSubscribed?: boolean }).__pushSubscribed = true; current = subscription; return subscription; },
    };
    Object.defineProperty(window, "PushManager", { configurable: true, value: class PushManager {} });
    Object.defineProperty(window, "Notification", { configurable: true, value: class Notification {
      static permission = "default";
      static async requestPermission() { this.permission = "granted"; (window as typeof window & { __pushPermissionRequested?: boolean }).__pushPermissionRequested = true; return "granted" as NotificationPermission; }
    } });
    const registration = { active: { state: "activated" }, pushManager: manager };
    Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: {
      ready: Promise.resolve(registration), getRegistration: async () => registration,
    } });
  });
  const id = `nsub_${"b".repeat(32)}`;
  const summary = { subscription_id: id, enabled: true, minimum_severity: "high", quiet_start: "22:00", quiet_end: "08:00", timezone: "Asia/Shanghai", target_path: "/" as const, created_at: "2026-09-15T00:00:00Z", updated_at: "2026-09-15T00:00:00Z", last_success_at: null, last_failure_at: null };
  let rows: typeof summary[] = [];
  await page.unroute("**/v1/notifications/capabilities");
  await page.unroute("**/v1/notifications/subscriptions");
  await page.route("**/v1/notifications/capabilities", (route) => route.fulfill({ json: { ok: true, configured: true, public_key: "B" + "A".repeat(86), minimum_severities: ["high", "critical"] } }));
  await page.route("**/v1/notifications/subscriptions", async (route) => {
    if (route.request().method() === "POST") { rows = [summary]; return route.fulfill({ status: 201, json: { ok: true, created: true, subscription: summary } }); }
    return route.fulfill({ json: { ok: true, subscriptions: rows } });
  });
  await page.route(`**/v1/notifications/subscriptions/${id}`, async (route) => {
    if (route.request().method() === "DELETE") { rows = []; return route.fulfill({ json: { ok: true, deleted: true } }); }
    const changes = route.request().postDataJSON() as Partial<typeof summary>;
    rows = [{ ...summary, ...changes }];
    return route.fulfill({ json: { ok: true, subscription: rows[0] } });
  });
  await page.route("**/v1/notifications/test", (route) => route.fulfill({ json: { ok: true, delivered: true } }));
  await page.goto("/?v=automation&automation_view=messages");
  await expect(page.getByRole("heading", { name: "关键事项通知" })).toBeVisible();
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushSubscribed?: boolean }).__pushSubscribed))).toBe(false);
  await page.getByRole("button", { name: "开启通知", exact: true }).click();
  await expect(page.getByText("这台设备已连接关键事项通知。")).toBeVisible();
  await expect(page.getByLabel("手机通知").getByText("已开启", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushPermissionRequested?: boolean }).__pushPermissionRequested))).toBe(true);
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushSubscribed?: boolean }).__pushSubscribed))).toBe(true);
  await page.getByRole("button", { name: "发送测试通知" }).click();
  await expect(page.getByText("测试通知已发出，请查看通知中心。")).toBeVisible();
  await page.getByRole("button", { name: "关闭此设备通知" }).click();
  await expect(page.getByText("这台设备的通知已关闭。")).toBeVisible();
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushUnsubscribed?: boolean }).__pushUnsubscribed))).toBe(true);
});

test("自动化 › 执行 shows held Tasks, waiting Projects, machines and a global pause", async ({ page }) => {
  const pauses: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/work/dispatch/pause") pauses.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=automation&automation_view=running");
  await expect(page.getByRole("heading", { level: 1, name: "执行" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "等你回答" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "托管中的电脑" })).toBeVisible();
  // A browser cannot host; it says how a computer is added and offers no separate product to install.
  await expect(page.locator(".oc-hosting")).toHaveCount(0);
  await expect(page.getByText("在跑 Agent 的电脑上安装 OC 应用", { exact: false })).toBeVisible();
  const held = page.locator(".oc-dispatch-lease").filter({ hasText: "algorithm_practice · Task #305" });
  await expect(held.getByRole("link", { name: "algorithm_practice · Task #305" })).toHaveAttribute("href", "/cockpit?v=work&work_view=dag&task=305&sel=305");
  await expect(held).toContainText("Claude Code · Singapore 2");
  await expect(held).toContainText("等你回答");
  await expect(held).toContainText("有问题等你回答");
  await expect(held).toContainText("已整理三道题的四段耗时");
  const project = page.locator(".oc-dispatch-project").filter({ hasText: "algorithm_practice" });
  await expect(project).toContainText("2 个 Task 等待领取");
  await expect(project.getByRole("link", { name: "最早等待：Task #306" })).toHaveAttribute("href", /task=306/);
  await expect(page.locator(".oc-dispatch-project").filter({ hasText: "focus" })).toContainText("本项目已暂停派发");
  await page.getByRole("button", { name: "暂停全部派发" }).click();
  await expect(page.getByText("派发已全部暂停", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "恢复全部派发" })).toBeVisible();
  expect(pauses).toEqual([{ paused: true }]);
  await held.getByRole("link", { name: "algorithm_practice · Task #305" }).click();
  await expect(page.locator(".oc-m5-lease")).toContainText("先复盘哪一道题？");
});

test("自动化 › 执行 shows the server refusal when a non-owner pauses everywhere", async ({ page }) => {
  await page.unroute("**/v1/work/dispatch/pause");
  await page.route("**/v1/work/dispatch/pause", (route) => route.fulfill({ status: 403, json: { detail: "only an owner may pause dispatch everywhere" } }));
  await page.goto("/cockpit?v=automation&automation_view=running");
  await page.getByRole("button", { name: "暂停全部派发" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "only an owner may pause dispatch everywhere" })).toBeVisible();
  await expect(page.getByText("派发已全部暂停", { exact: true })).toHaveCount(0);
});

test("自动化 › 执行 pauses one Project without touching the others", async ({ page }) => {
  const pauses: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/work/dispatch/pause") pauses.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=automation&automation_view=running");
  const project = page.locator(".oc-dispatch-project").filter({ hasText: "algorithm_practice" });
  await project.getByRole("button", { name: "暂停本项目派发" }).click();
  await expect(project).toContainText("本项目已暂停派发");
  await expect(project.getByRole("button", { name: "恢复本项目派发" })).toBeVisible();
  await expect(page.getByRole("button", { name: "暂停全部派发" })).toBeVisible();
  expect(pauses).toEqual([{ paused: true, project: "algorithm_practice" }]);
});

test("Work filtered by a Project shows one Root per affair and keeps the filter into the dependency graph", async ({ page }) => {
  await page.goto("/cockpit?v=work&project=algorithm_practice");
  await expect(page.getByRole("navigation", { name: "工作视图" }).getByRole("link")).toHaveText(["看板", "依赖图", "项目自动化"]);
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice&task=305/);
  await expect(page.getByRole("heading", { level: 1, name: "DP 状态定义复盘" })).toBeVisible();
  // The narrow column keeps the board's tasks; the object has 概况, 内容 and 进展.
  await expect(page.getByRole("navigation", { name: "任务" }).locator('[data-task-row="305"]')).toHaveAttribute("aria-current", "true");
  await expect(page.locator(".oc-m5-lease")).toBeVisible();
  await page.getByRole("link", { name: "看依赖图 · 3 个 Task" }).click();
  await expect(page).toHaveURL(/v=work&work_view=dag&project=algorithm_practice&task=305$/);
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await page.goto("/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305");
  const root = page.getByRole("article", { name: "DP 状态定义复盘" });
  await expect(root.getByRole("button", { name: "移除 Task 304 依赖" })).toBeVisible();
  await expect(root.getByText("这是最后一步", { exact: true })).toBeVisible();
  await root.getByText("事项说明", { exact: true }).click();
  await expect(root.getByText("目标：完成 DP 状态定义复盘。")).toBeVisible();
  await page.getByRole("navigation", { name: "工作视图" }).getByRole("link", { name: "看板" }).click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice&task=305/);
  await expect(page.getByRole("navigation", { name: "工作视图" }).getByRole("link", { name: "看板" })).toHaveAttribute("aria-current", "page");
});

test("Project page opens one object beside a keyboard-safe project tree", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  // One page: no 概况 / 内容 tabs and no separate directory drawer.
  await expect(page.getByRole("navigation", { name: "项目页面" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "项目目录", exact: true })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "项目内容目录" })).toBeVisible();
  const tree = page.getByRole("tree", { name: "项目目录" });
  await expect(tree).toBeVisible();
  await expect(tree.getByRole("treeitem")).not.toHaveCount(0);
  await expect(tree.locator('[role="treeitem"][tabindex="0"]')).toHaveCount(1);
  const selectedProject = tree.getByRole("treeitem", { name: /algorithm_practice/ });
  await expect(selectedProject).toHaveAttribute("aria-current", "page");
  await selectedProject.focus();
  await page.keyboard.press("ArrowUp");
  const learning = tree.getByRole("treeitem", { name: /学习.*learning/ });
  await expect(learning).toBeFocused();
  await expect(learning).toHaveAttribute("tabindex", "0");
  await expect(selectedProject).toHaveAttribute("tabindex", "-1");
  await page.goto("/cockpit?today_view=direction");
  await expect(page).toHaveURL(/\?v=automation$/);
  await expect(page.getByLabel("方向")).toBeVisible();
});

test("legacy Project Resources retrieve original bodies on demand", async ({ page }) => {
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice&ptab=resources&path=resources");
  await expect(page).toHaveURL(/obj=project%3Aalgorithm_practice&path=resources$/);
  await page.locator('[data-resource-path="resources/memory.md"]').click();
  await expect(page).toHaveURL(/doc=project%3A%2F%2Falgorithm_practice%2Fcontext%2Fresources%2Fmemory.md/);
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
});

test("retired Notebook links land on the home page", async ({ page }) => {
  for (const link of ["/cockpit?v=notebook", "/cockpit?v=notebook&notebook=source&note=inbox%2Fdp-review.md",
    "/cockpit?v=memory&knowledge=notebook"]) {
    await page.goto(link);
    await expect(page).toHaveURL(/\/cockpit$/);
    await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
  }
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "笔记", exact: true })).toHaveCount(0);
});

test("M6 System issues one-time admission and distinguishes health states", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeVisible();
  const agents = page.getByRole("region", { name: "已接入的 Agent" });
  await expect(agents.getByRole("button", { name: /Claude Code · Singapore 2/ })).toBeVisible();
  await expect(agents.getByRole("button", { name: /Codex/ })).toBeVisible();
  await page.getByRole("group", { name: "功能区" }).getByRole("button", { name: "接入 Agent", exact: true }).click();
  await expect(page).toHaveURL(/\?v=agent&agent_view=connect$/);
  await expect(page.getByRole("heading", { name: "让 Agent 接入 OC" })).toBeVisible();
  // With no announced public origin, the setup contract is the OC origin this browser is talking to.
  const origin = new URL(page.url()).origin;
  await expect(page.getByRole("region", { name: "接入 Agent" })).toContainText(`${origin}/mcp`);
  await expect(page.getByText("curl -fsSL https://oc.example.test/oc | bash", { exact: true })).toHaveCount(0);
  await expect(page.locator('a[href*="oc.enjoyapier.cloud/setup"]')).toHaveCount(0);
  await page.goto("/cockpit?v=onboarding&connection_view=programs");
  await expect(page).toHaveURL(/connection_view=programs/);
  await expect(page.getByRole("table", { name: "程序访问凭据" }).getByText("Codex", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "添加程序访问" }).click();
  await page.getByLabel("连接名称").fill("runner-02");
  await page.getByRole("button", { name: "创建一次性配置" }).click();
  await expect(page.getByText("runner-02 的一次性配置")).toBeVisible();
  await expect(page.getByText(/fixture-secret/)).toBeVisible();

  await page.route("**/v1/operations/catalog", (route) => route.fulfill({ json: { ...spaceAuthorityFixture().catalog, health_available: false } }));
  await page.goto("/cockpit?v=onboarding&system=health");
  await expect(page.getByText("health_receipt_unavailable").first()).toBeVisible();
  await page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link", { name: /存储/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "存储健康" })).toBeVisible();
  await page.getByRole("button", { name: /beijing/ }).click();
  await expect(page.getByRole("article").getByText("mount_ok=true · usage_percent=94")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link")).toHaveText(["数据源", "存储"]);
});

test("Project Resources preserve 390px list-to-reader navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice&ptab=resources&path=resources&doc=project%3A%2F%2Falgorithm_practice%2Fcontext%2Fresources%2Fmemory.md");
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
  const layout = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, offenders: [...document.querySelectorAll<HTMLElement>("body *")].filter((element) => element.getBoundingClientRect().right > document.documentElement.clientWidth + 1).slice(0, 8).map((element) => ({ tag: element.tagName, className: element.className, right: element.getBoundingClientRect().right, width: element.getBoundingClientRect().width })) }));
  expect(layout.width, JSON.stringify(layout.offenders)).toBeLessThanOrEqual(layout.client);
});

test("reported Automation reads intent without offering native start control", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && request.url().includes("/v1/resident/")) writes.push(request.url()); });
  await page.goto("/cockpit?v=agent&agent_view=automation");
  await page.locator(".oc-m7-job-index > button").filter({ hasText: "每日复盘" }).click();
  await expect(page).toHaveURL(/job=resident-automation/);
  await page.getByText("任务意图", { exact: true }).click();
  await expect(page.getByText("复盘今日事实、判断和下一步。")).toBeVisible();
  for (const name of ["立即运行", "暂停", "恢复", "暂停排期", "恢复排期", "设置", "编辑", "删除"]) await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "＋ 安排任务" })).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("Automation with no Provider cannot create or imply an execution host", async ({ page }) => {
  await page.route("**/v1/resident/{providers,automations?*}", (route) => route.fulfill({ json: { schema: "oc.resident-automation-page/1", observed_at: "2026-09-04T12:00:00Z", providers: [], automations: [], partial: false, sources: [] } }));
  await page.goto("/cockpit?v=automation&automation_view=schedules");
  await expect(page.getByText("还没有 Agent 登记定时任务。", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "＋ 安排任务" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "立即运行", exact: true })).toHaveCount(0);
});

test("Information catalog retains inbound, application and outbound reports from a generic Provider", async ({ page }) => {
  await page.goto("/cockpit?v=onboarding&system=integrations");
  for (const group of ["Provider 能力", "入站连接", "应用与工具连接", "出站连接"]) await expect(page.getByText(group, { exact: true }).first()).toBeVisible();
  await expect(page.getByText("飞书群消息", { exact: true })).toBeVisible();
  await expect(page.getByText("新闻与订阅源", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /OC App · Contexture/ }).click();
  await expect(page).toHaveURL(/capability=resident-connection/);
  await expect(page.getByText("External Agent", { exact: true }).last()).toBeVisible();
  await page.reload();
  await expect(page.getByText("External Agent", { exact: true }).last()).toBeVisible();
  await page.goBack();
  await expect(page).not.toHaveURL(/capability=/);
});

test("Provider API authentication failure refreshes the principal instead of preserving false access", async ({ page }) => {
  let probes = 0;
  let loginReturn = "";
  await page.unroute("**/v1/me");
  await page.route("**/v1/me", (route) => { probes += 1; return route.fulfill({ json: probes === 1 ? { login_required: true, authed: true, user: "founder", principal: { kind: "founder", id: "e2e" } } : { login_required: true, authed: false, user: null, principal: null } }); });
  await page.unroute("**/v1/resident/{providers,connections?*}");
  await page.route("**/v1/resident/{providers,connections?*}", (route) => route.fulfill({ status: 401, json: { error: "authentication_required" } }));
  await page.route("**/v1/auth/start?*", (route) => {
    loginReturn = new URL(route.request().url()).searchParams.get("return_to") ?? "";
    return route.fulfill({ contentType: "text/html", body: "<h1>Identity provider</h1>" });
  });
  await page.goto("/cockpit?v=onboarding&system=integrations");
  await expect(page.getByRole("heading", { name: "Identity provider" })).toBeVisible();
  await expect.poll(() => loginReturn).toBe("/cockpit?v=onboarding&system=integrations");
  expect(probes).toBeGreaterThanOrEqual(2);
});

test("M8 Team lists its members by group and decides a draft in Review through the single path", async ({ page }) => {
  const decisions: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/team/draft-decision") decisions.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=team");
  await expect(page.getByRole("heading", { level: 1, name: "团队" })).toBeVisible();
  await expect(page.getByRole("region", { name: "培养中" })).toContainText("release-check");
  await expect(page.getByRole("region", { name: "内置" }).locator("[data-member-row]")).toHaveText([/architect/, /operator/]);
  await expect(page.getByRole("navigation", { name: /Role 分区/ })).toHaveCount(0);
  // The filter narrows every group.
  await page.getByRole("searchbox", { name: "搜索成员" }).fill("operator");
  await expect(page.locator("[data-member-row]")).toHaveText([/operator/]);
  await expect(page).toHaveURL(/\?v=team&q=operator$/);
  await page.getByRole("searchbox", { name: "搜索成员" }).fill("");
  const card = page.locator('.oc-resource-review[data-kind="draft"]');
  await expect(card).toContainText("跨来源读取缺少拒绝态证据。");
  await card.getByRole("button", { name: "Accept" }).click();
  await expect.poll(() => decisions).toEqual([{ draft_id: "draft-m8", decision: "approve", note: "" }]);
  // Retired Role-tree and Skill/Tool links land on the team.
  await page.goto("/cockpit?v=team&team_view=tools");
  await expect(page).toHaveURL(/\?v=team$/);
});

test("M8 one member shows its body, capabilities and versions, and edits through a draft", async ({ page }) => {
  const drafts: { body: string; name: string }[] = [];
  const reverts: unknown[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path === "/v1/team/drafts" && request.method() === "POST") drafts.push(request.postDataJSON());
    if (path === "/v1/graph/revert") reverts.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=team");
  await page.locator('[data-member-row="architect"]').click();
  await expect(page).toHaveURL(/\?v=team&obj=role%3Aarchitect$/);
  await expect(page.getByRole("heading", { level: 1, name: "architect" })).toBeVisible();
  await expect(page.locator(".oc-team-facts")).toContainText("约束系统边界并审阅演进证据。");
  const body = page.getByRole("region", { name: "正文与能力" });
  for (const name of ["architecture-review", "source-grounding", "records.read"]) await expect(body.locator(".oc-team-capability", { hasText: name })).toHaveCount(1);
  // Accepted metadata only: no procedure is invented for a Skill.
  await body.locator(".oc-team-capability", { hasText: "source-grounding" }).locator("summary").click();
  await expect(body.getByText("这里只公开了它的摘要。").first()).toBeVisible();
  await page.getByRole("group", { name: "功能区" }).getByRole("button", { name: "历史版本", exact: true }).click();
  const history = page.locator("#team-history");
  await expect(history).toBeFocused();
  await expect(history.locator("li")).toHaveCount(2);
  await expect(history.locator("li").first()).toContainText("收紧来源核验");
  await history.getByRole("button", { name: "退回到这一版" }).click();
  await history.getByRole("button", { name: "退回", exact: true }).click();
  await expect(history.getByRole("status")).toHaveText("已退回。");
  expect(reverts).toEqual([{ target_revision: "1", reason: "退回成员到第 1 版", node_ids: [expect.stringContaining("architect")] }]);
  await page.getByRole("group", { name: "功能区" }).getByRole("button", { name: "编辑", exact: true }).click();
  const form = page.getByRole("dialog", { name: "编辑「architect」" });
  await form.getByLabel("正文").fill("先读证据，再核对边界。");
  await form.getByRole("button", { name: "提交草案" }).click();
  await expect(page.getByRole("status").filter({ hasText: "已提交草案，在右侧 Review 里决定。" })).toBeVisible();
  expect(drafts).toHaveLength(1);
  expect(drafts[0]!.name).toBe("architect");
  expect(drafts[0]!.body).toContain("schema: oc.team-graph-draft/1\nop: update_profile\nprofile: architect");
  // A member in training has nothing to edit yet.
  await page.goto("/cockpit?v=team&obj=role%3Arelease-check");
  await expect(page.getByRole("heading", { level: 1, name: "release-check" })).toBeVisible();
  await expect(page.getByText("草案「招新：发布检查」通过后成为正式成员。", { exact: false })).toBeVisible();
});

test("M8 Architecture opens Role, Skill and Tool nodes with routing descriptions", async ({ page }) => {
  await page.goto("/cockpit?v=onboarding&system=architecture&role_surface=runtime&role_ref=team%2Farchitect");
  await expect(page.getByText("约束系统边界。", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /source-grounding.*绑定来源/ }).click();
  await expect(page).toHaveURL(/role_ref=team%2Farchitect%2Fskills%2Fsource-grounding/);
  await expect(page.getByText("绑定来源。", { exact: true })).toBeVisible();
  await expect(page.getByText("找到一手来源。", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "architect →" }).click();
  await page.getByRole("button", { name: /records\.read.*读取回执/ }).click();
  await expect(page.getByText("读取回执。", { exact: true })).toBeVisible();
  await expect(page.getByText("receipt_id", { exact: true })).toBeVisible();
});

test("M8 Infra preserves four axes, ranked exceptions and selected object detail at effective 200% scale", async ({ page }) => {
  await page.setViewportSize({ width: 720, height: 640 });
  await page.goto("/cockpit?v=onboarding&system=infra");
  await expect(page.getByRole("heading", { name: "基础设施承重图" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Assistant Stream/ }).first()).toBeVisible();
  await page.getByRole("link", { name: /能力承载/ }).click();
  await expect(page).toHaveURL(/axis=backing/);
  await page.getByRole("button", { name: /Assistant Stream/ }).last().click();
  await expect(page).toHaveURL(/obj=infra%3Aassistant-stream/);
  await expect(page.getByText("last probe timed out")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M8 Architecture restores Role deep links and retains ancestors when a member matches search", async ({ page }) => {
  await page.goto("/cockpit?v=onboarding&system=architecture&role_ref=system%2Faccount");
  await expect(page.getByRole("heading", { name: "Account Authority" })).toBeVisible();
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("session-epoch");
  await expect(page.getByRole("treeitem", { name: /System.*system/ })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /Account Authority.*system\/account/ })).toBeVisible();
  await page.getByRole("link", { name: /运行命令面/ }).click();
  await expect(page).toHaveURL(/role_surface=runtime/);
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("receipt_id");
  await expect(page.getByRole("treeitem", { name: /Team.*team/ })).toBeVisible();
  await page.getByRole("treeitem", { name: /^architect team\/architect/i }).click();
  await expect(page.getByRole("button", { name: /records\.read.*读取回执/ })).toBeVisible();
});

test("M8 keeps graph engines out of the ordinary Team directory", async ({ page }) => {
  // Two document navigations are required to prove the initial shell and the
  // Team directory both remain free of graph-engine resources.
  test.setTimeout(60_000);
  await page.goto("/");
  expect(await page.evaluate(() => performance.getEntriesByType("resource").some((entry) => entry.name.includes("cytoscape")))).toBe(false);
  await page.goto("/cockpit?v=team");
  await expect(page.locator('[data-member-row="architect"]')).toBeVisible();
  expect(await page.evaluate(() => performance.getEntriesByType("resource").some((entry) => entry.name.includes("cytoscape")))).toBe(false);
});

test("M8 Team keeps a 500-member fixture operable while capabilities remain member capabilities", async ({ page }) => {
  const roleNodes: Record<string, unknown>[] = [];
  const rootMembers: Record<string, unknown>[] = [];
  for (let index = 0; index < 520; index += 1) {
    const ref = `team/role-${index}`;
    const skillRef = `${ref}/skill-${index}`;
    rootMembers.push({ ref, kind: "role", slot: "child" });
    roleNodes.push({ ref, name: `Role ${index}`, kind: "role", description: `Capability owner ${index}`, presentation: null, plane: "model", parent_ref: "team", ordinal: index, members: [{ ref: skillRef, kind: "skill", slot: "skill" }], uses: [], dependents: [], role: { authored_instructions: "bounded", effective_instructions: "bounded", pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: {} });
    roleNodes.push({ ref: skillRef, name: `Skill ${index}`, kind: "skill", description: "stress capability", presentation: null, plane: "model", parent_ref: ref, ordinal: 0, members: [], uses: [], dependents: [], role: null, skill: { authored_instructions: "", effective_instructions: "" }, tool: null, extensions: {} });
  }
  const source = structuredClone(m8RoleMapFixture) as unknown as { surfaces: Array<{ id: string; catalog: { nodes: Record<string, unknown>[] } }> };
  const root = source.surfaces[0]!.catalog.nodes.find((node) => node.ref === "team")!;
  root.members = rootMembers;
  root.uses = [];
  source.surfaces[0]!.catalog.nodes = [root, ...roleNodes];
  const stressed = managedM8TeamTree(source as unknown as Parameters<typeof managedM8TeamTree>[0]);
  await page.route("**/v1/team/tree", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(stressed) }));
  await page.goto("/cockpit?v=team");
  const started = Date.now();
  await expect(page.locator(".oc-team-collection > header")).toContainText("520 个内置", { timeout: 10_000 });
  await page.getByRole("searchbox", { name: "搜索成员" }).fill("Role 519");
  await expect(page.locator("[data-member-row]")).toHaveCount(1);
  await page.locator("[data-member-row]").click();
  await expect(page.getByRole("heading", { level: 1, name: /Role 519/ })).toBeVisible();
  await expect(page.locator(".oc-team-capability", { hasText: "Skill 519" })).toHaveCount(1);
  expect(Date.now() - started).toBeLessThan(12000);
});

test("M8 Architecture searches a 1100-Role tree while preserving its root ancestor", async ({ page }) => {
  const roles = Array.from({ length: 1100 }, (_, index) => ({ ref: `system/role-${index}`, name: `Role ${index}`, kind: "role", description: `Declared role ${index}`, presentation: null, plane: "model", parent_ref: "system", ordinal: index, members: [], uses: [], dependents: [], role: { authored_instructions: "read boundary", effective_instructions: "read boundary", pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: {} }));
  const stressed = structuredClone(m8RoleMapFixture) as unknown as { surfaces: Array<{ catalog: { nodes: Record<string, unknown>[]; counts: { role: number; skill: number; tool: number } } }> };
  const root = stressed.surfaces[1]!.catalog.nodes.find((node) => node.ref === "system")!;
  root.members = roles.map((role) => ({ ref: role.ref, kind: "role", slot: "child" }));
  stressed.surfaces[1]!.catalog.nodes = [root, ...roles];
  stressed.surfaces[1]!.catalog.counts = { role: 1101, skill: 0, tool: 0 };
  await page.route("**/v1/system/role-map", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(stressed) }));
  await page.goto("/cockpit?v=onboarding&system=architecture");
  const started = Date.now();
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("Role 1099");
  await expect(page.getByRole("treeitem", { name: /System.*system/ })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /Role 1099.*system\/role-1099/ })).toBeVisible();
  expect(Date.now() - started).toBeLessThan(12000);
});

test("M9 Agent domain answers only who can reach the space; running work lives under 自动化", async ({ page }) => {
  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeVisible();
  const views = page.getByRole("navigation", { name: "Agent 视图" });
  await expect(views.getByRole("link")).toHaveText(["已连接 2", "接入新 Agent"]);
  const global = page.getByRole("navigation", { name: "业务导航" });
  await expect(global.getByRole("link", { name: "Agent", exact: true })).toBeVisible();
  const primaryLinks = global.locator(".oc-application-navigation__domain-row > a");
  await expect(primaryLinks.filter({ hasText: /工作台/ })).toHaveCount(0);
  await expect(primaryLinks.filter({ hasText: "自动化" })).toHaveCount(1);
  // Rename and disconnect sit in the connection scope; the ribbon does not offer them.
  await page.goto("/cockpit?v=agent&agent=agent-claude-studio");
  const ribbon = page.getByRole("group", { name: "功能区" });
  await expect(ribbon.getByRole("button", { name: /盘点自己/ })).toBeVisible();
  await expect(ribbon.getByRole("button", { name: /改名|断开/ })).toHaveCount(0);
});

test("M9 an Agent shows its sessions and self-description, and its 归档方案 is decided in Review", async ({ page }) => {
  const decisions: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/reconciliation/decision") decisions.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=agent");
  await expect(page.locator('.oc-agent-card[data-agent-row="agent-claude-studio"]')).toContainText("2 段 · 1 段待你批准");
  await page.locator('.oc-agent-card[data-agent-row="agent-claude-studio"] .oc-agent-card__title').click();
  await expect(page).toHaveURL(/\?v=agent&agent=agent-claude-studio$/);
  await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
  const sessions = page.locator(".oc-agent-sessions");
  await expect(sessions.locator("li")).toHaveCount(2);
  await expect(sessions.locator("li").first()).toContainText("DP 复盘会话");
  await expect(sessions.locator("li").first()).toContainText("待你批准");
  await expect(sessions.locator("li").last()).toContainText("不归档");
  await expect(page.locator(".oc-agent-self")).toContainText("代码评审、写测试、前端设计");
  await expect(page.locator(".oc-agent-self")).toContainText("GitHub、浏览器、这台电脑的文件");
  const card = page.locator('.oc-resource-review[data-kind="plan"]');
  await expect(card).toContainText("想把「DP 复盘会话」归入「algorithm_practice」：1 页。");
  await card.getByRole("button", { name: "看方案" }).click();
  await expect(card).toContainText("写入项目资料：沉淀明确选择的 Agent 上下文");
  await card.getByRole("button", { name: "Accept" }).click();
  await expect(sessions.locator("li").first()).toContainText("已归档");
  await expect(card).toHaveCount(0);
  expect(decisions).toHaveLength(1);
  expect(decisions[0]).toMatchObject({ plan_digest: "a".repeat(64), decision: "approve_exact", run_ref: `rrun_${"1".repeat(32)}` });
});

test("M9 retired 知识同步 links land on Agent", async ({ page }) => {
  for (const link of ["/cockpit?v=agent&agent_view=knowledge&session=session-m9", `/cockpit?v=agent&agent_view=knowledge&agent=codex&run=rrun_${"1".repeat(32)}`]) {
    await page.goto(link);
    await expect(page).toHaveURL(/\/cockpit\?v=agent$/);
    await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeVisible();
  }
});

test("M9 Agent connections show how each Agent takes work and offer no way to wake one", async ({ page }) => {
  const retired: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/work/agents/ping") retired.push(request.url());
  });
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeVisible();
  const cards = page.getByRole("region", { name: "已接入的 Agent" });
  // Only an online OC Autopilot takes work by itself; every other Agent is told by its person.
  const claude = cards.locator(".oc-agent-card").filter({ hasText: "Claude Code · Singapore 2" });
  await expect(claude.locator(".oc-agent-chip")).toHaveText("自动领取 · 托管中");
  await expect(claude).toContainText("托管中，自己领");
  const codex = cards.locator(".oc-agent-card").filter({ hasText: "Codex" });
  await expect(codex.locator(".oc-agent-chip")).toHaveText("由你提醒");
  await expect(codex).toContainText("还没有调用过 OC");
  await expect(page.getByRole("button", { name: "叫一声" })).toHaveCount(0);
  await expect(page.getByText(/实测响应|定时查看|唤醒方式|随叫随到/)).toHaveCount(0);
  await codex.locator(".oc-agent-card__title").click();
  const object = page.getByRole("article", { name: "Codex" });
  await expect(object).toContainText("去 OC 领任务");
  await expect(object).toContainText("也不需要为 OC 设置定时任务");
  expect(retired).toEqual([]);
  await expect(page.getByText(/Host|oc agent|--managed/)).toHaveCount(0);
});

test("M9 legacy Workbench, execution and machine routes replace into Agent canonical URLs", async ({ page }) => {
  await page.goto("/cockpit?v=workbench&runtime_view=resources&runtime_resource=agent-claude-studio");
  await expect(page).toHaveURL(/v=agent&agent=agent-claude-studio/);
  await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
  await page.goto("/cockpit?v=onboarding&connection_view=add");
  await expect(page).toHaveURL(/\/cockpit\?v=agent$/);
  await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeVisible();
  for (const legacy of [
    "/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305&entry=project.task",
    "/cockpit?v=workbench&workbench=execution&session=session-m9",
    "/cockpit?v=runtime&session=session-m9",
  ]) {
    await page.goto(legacy);
    await expect(page).toHaveURL(/\/cockpit\?v=automation&automation_view=running/);
    await expect(page.getByRole("heading", { level: 1, name: "执行" })).toBeVisible();
  }
});

const waitingQuestion = {
  schema: "oc.message-view/1", disposition: null, effective_disposition: "unread", unseen: false, decision: null,
  type: { id: "question", name: "提问", handling: "ask" }, module: "work", waiting_on: "you",
  message: { ref: "message://wait-305", message_type: "work.lease.waiting", summary: "Claude Code 问：先复盘哪一道题？",
    occurred_at: "2026-09-04T13:58:00+08:00", subject_refs: ["work://task/305"], evidence_refs: [] },
  observed_at: "2026-09-04T14:00:00+08:00",
};

test("M9 a Task's question is answered in Review and its progress keeps the timeline", async ({ page }) => {
  const answers: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/work/lease/answer") answers.push(request.postDataJSON());
  });
  await page.route("**/v1/attention", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.attention/1", items: [waitingQuestion], waiting: 1, observed_at: "2026-09-04T14:00:00+08:00",
    modules: Object.fromEntries(["project", "work", "team", "system", "automation", "agent"].map((name) => [name, { waiting: name === "work" ? 1 : 0, unseen: 0 }])),
  } }));
  await page.goto("/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305");
  const lease = page.locator(".oc-m5-lease");
  await expect(lease).toContainText("等你回答");
  await expect(lease).toContainText("Claude Code · Singapore 2");
  await expect(lease).toContainText("已整理三道题的四段耗时（40%）");
  await expect(lease).toContainText("在右侧 Review 里回答");
  const review = page.getByRole("complementary", { name: "待决定与改动记录" });
  const card = review.locator('.oc-resource-review[data-kind="question"]');
  await expect(card).toContainText("先复盘哪一道题？");
  await card.getByRole("button", { name: "编辑距离" }).click();
  await expect.poll(() => answers).toEqual([{ task_id: "305", answer: "编辑距离", question_id: "q-305" }]);
  await expect(lease.locator("header strong")).toHaveText("进行中");
  await expect(lease.getByText(/进展时间线/)).toBeVisible();
  await expect(lease.locator(".oc-m5-lease-timeline li")).toHaveCount(4);
  await lease.getByText(/之前的领取/).click();
  await expect(lease).toContainText("第 1 次 · Claude Code · Singapore 2");
  await expect(lease).toContainText("租约到期未续");
  await expect(page.getByText(/Session|tokens|人工接管/)).toHaveCount(0);
});

test("M9 the ribbon adds a note, steers, pauses and stops the holder with confirmation", async ({ page }) => {
  const controls: unknown[] = [];
  const notes: unknown[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path === "/v1/work/lease/control") controls.push(request.postDataJSON());
    if (path === "/v1/work/comments" && request.method() === "POST") notes.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305");
  const ribbon = page.getByRole("group", { name: "功能区" });
  const lease = page.locator(".oc-m5-lease");
  await expect(lease).toContainText("Claude Code · Singapore 2");
  await ribbon.getByRole("button", { name: "补充说明", exact: true }).click();
  const form = page.getByRole("dialog", { name: "补充说明" });
  await form.getByLabel("补充说明").fill("先做编辑距离");
  await form.getByLabel(/同时作为新方向/).check();
  await form.getByRole("button", { name: "补充", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "已补充，并发给正在做的 Agent。" })).toBeVisible();
  await expect(lease).toContainText("当前方向：先做编辑距离");
  await expect(page.locator(".oc-work-notes")).toContainText("先做编辑距离");
  await ribbon.getByRole("button", { name: "暂停", exact: true }).click();
  await expect(lease).toContainText("已要求暂停");
  await ribbon.getByRole("button", { name: "暂停", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "已让它继续。" })).toBeVisible();
  await ribbon.getByRole("button", { name: "停止", exact: true }).click();
  const confirm = page.getByRole("alertdialog", { name: "停止这次执行？" });
  await expect(confirm).toContainText("任务会被标记为阻塞");
  await confirm.getByRole("button", { name: "确认停止" }).click();
  await expect(lease).toContainText("尚未被任何 Agent 领取");
  expect(notes).toEqual([{ task_id: "305", body: "先做编辑距离" }]);
  expect(controls).toEqual([
    { task_id: "305", action: "steer", note: "先做编辑距离", expected_control_revision: 1 },
    { task_id: "305", action: "pause", expected_control_revision: 2 },
    { task_id: "305", action: "resume", expected_control_revision: 3 },
    { task_id: "305", action: "stop", expected_control_revision: 4 },
  ]);
});

test("M9 an unheld Task explains how an Agent claims it", async ({ page }) => {
  await page.unroute((url) => url.pathname === "/v1/work/lease");
  await page.route((url) => url.pathname === "/v1/work/lease", (route) => route.fulfill({ json: {
    project: "algorithm_practice", task_id: "305", task_status: "blocked", lease: null, attempts: [], timeline: [],
    observed_at: "2026-09-04T14:00:00+08:00",
  } }));
  await page.goto("/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305");
  const lease = page.locator(".oc-m5-lease");
  await expect(lease).toContainText("尚未被任何 Agent 领取");
  await page.getByRole("group", { name: "功能区" }).getByRole("button", { name: "停止", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "现在没有 Agent 在做这个任务，没有可停止的。" })).toBeVisible();
});

test("legacy Agent and project Automation links replace into 自动化 › 定时", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=automation");
  await expect(page).toHaveURL(/v=automation&automation_view=schedules$/);
  await expect(page.getByRole("heading", { level: 1, name: "定时" })).toBeVisible();
  await expect(page.getByText("这些定时任务跑在各个 Agent 自己那边。OC 只记录，不执行也不触发。")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "自动化", exact: true }).getByRole("link")).toHaveText(["中控", /^消息/, "执行", "定时"]);
  await expect(page.getByRole("navigation", { name: "自动化类型" })).toHaveCount(0);
  await expect(page.getByText("每日复盘", { exact: true }).first()).toBeVisible();
  await page.goto("/cockpit?v=agent&agent_view=automation&automation_view=projects&project=algorithm_practice");
  await expect(page).toHaveURL(/v=automation&automation_view=schedules$/);
  await expect(page.getByRole("heading", { level: 1, name: "定时" })).toBeVisible();
});

test("M9 an unreachable dispatch read is an explicit failure, not an empty overview", async ({ page }) => {
  await page.unroute((url) => url.pathname === "/v1/work/dispatch");
  await page.route((url) => url.pathname === "/v1/work/dispatch", (route) => route.fulfill({ status: 503, json: { detail: "dispatch store unavailable" } }));
  await page.goto("/cockpit?v=automation&automation_view=running");
  await expect(page.getByRole("heading", { level: 1, name: "执行情况暂时读取不到" })).toBeVisible();
  await expect(page.getByText("dispatch store unavailable")).toBeVisible();
  await expect(page.getByRole("button", { name: "重新读取" })).toBeVisible();
});

test("M9 Agent connection selection survives refresh and Back", async ({ page }) => {
  // This contract deliberately performs four document/history navigations.
  // Keep each assertion at the shared strict timeout, but give the complete
  // multi-navigation journey enough wall-clock budget on a loaded test host.
  test.setTimeout(120_000);
  await page.goto("/");
  await page.goto("/cockpit?v=agent&agent_view=connections&agent=agent-claude-studio");
  await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
  await page.reload(); await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
  await page.getByRole("navigation", { name: "全部 Agent" }).getByRole("button", { name: "Codex", exact: true }).click();
  await expect(page).toHaveURL(/agent=agent-codex-laptop/);
  await page.goBack();
  await expect(page).toHaveURL(/agent=agent-claude-studio/);
  await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
});

test("M5 completes the Project materials reading journey and continues into its Work", async ({ page }) => {
  test.slow();
  await page.goto("/cockpit?v=projects");
  await expect(page.locator("[data-project-row]")).toHaveCount(2);
  await page.locator('[data-project-row="algorithm_practice"] > button').click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByText("建立可复盘的算法训练闭环。").first()).toBeVisible();
  await page.locator('[data-resource-path="resources"]').click();
  await page.locator('[data-resource-path="resources/memory.md"]').click();
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();

  await page.getByRole("link", { name: /^进行中 .* 阻塞 .* 就绪/ }).click();
  await expect(page).toHaveURL(/\/cockpit\?v=work&project=algorithm_practice$/);
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await expect(page.locator(".oc-m5-lease")).toContainText("Claude Code · Singapore 2");
  await page.getByRole("link", { name: "看依赖图 · 3 个 Task" }).click();
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
});

test("M4 mobile shell opens a focused business navigator", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=projects");
  await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "展开业务导航" }).click();
  const dialog = page.getByRole("dialog", { name: "业务导航" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("link", { name: /团队/ }).click();
  await expect(page).toHaveURL(/\?v=team$/);
  await expect(dialog).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("Mobile Next primary controls keep 44px touch targets", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m");
  await expect(page.getByRole("heading", { level: 1, name: "等你" })).toBeVisible();

  const targets = [
    page.getByRole("link", { name: "ContextOctopus 移动工作台首页" }),
    page.getByRole("button", { name: "退出" }),
    page.getByRole("button", { name: "标记已读" }),
    page.getByRole("button", { name: "两小时后提醒" }),
    ...await page.getByRole("navigation", { name: "主要导航" }).getByRole("link").all(),
  ];
  for (const target of targets) await expectTouchTarget(target);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M10 mobile More reaches System with modal focus return", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const more = page.getByRole("button", { name: "更多" });
  const box = await more.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
  await more.click();
  const dialog = page.getByRole("dialog", { name: "更多产品入口" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "关闭更多产品入口" })).toBeFocused();
  await dialog.getByRole("link", { name: /系统/ }).click();
  await expect(page).toHaveURL(/\?v=onboarding&connection_view=programs$/);
  await expect(page.getByRole("heading", { name: "外部程序凭据" })).toBeVisible();
  await more.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(more).toBeFocused();
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  const layout = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, offenders: [...document.querySelectorAll<HTMLElement>("body *")].filter((element) => element.getBoundingClientRect().right > document.documentElement.clientWidth + 1).slice(0, 8).map((element) => ({ tag: element.tagName, className: element.className, right: element.getBoundingClientRect().right, width: element.getBoundingClientRect().width })) }));
  expect(layout.width, JSON.stringify(layout.offenders)).toBeLessThanOrEqual(layout.client);
});

test("M10 mobile network loss is explicit and offline shell is fail-closed", async ({ page, context }) => {
  let writes = 0;
  page.on("request", (request) => { if (request.method() === "POST" && new URL(request.url()).pathname.startsWith("/v1/messages/")) writes += 1; });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=automation&automation_view=messages");
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await context.setOffline(true);
  const status = page.locator(".oc-cache-status [role='status']");
  await expect(status).toContainText("当前离线");
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await page.getByRole("button", { name: /决定是否调整动态规划训练配比/ }).click();
  await page.getByRole("button", { name: "标记已读", exact: true }).click();
  await expect(page.locator(".oc-cache-status [role='alert']")).toContainText("离线");
  expect(writes).toBe(0);
  await context.setOffline(false);
  await expect(status).not.toContainText("当前离线");
  await page.goto("/offline.html");
  await expect(page.getByRole("heading", { name: "暂时无法连接 Workspace" })).toBeVisible();
  await expect(page.getByText(/已打开的工作面可以继续查看上次读取的内容/)).toBeVisible();
});

test("offline status remains explicit when browser persistence is unavailable", async ({ page, context }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "indexedDB", {
      configurable: true,
      get() { throw new DOMException("Storage is unavailable", "SecurityError"); },
    });
  });
  await page.goto("/m");
  await expect(page.getByText("决定是否调整动态规划训练配比", { exact: true })).toBeVisible();
  const cache = page.locator(".oc-cache-status");
  await expect(cache.getByRole("alert")).toContainText("离线缓存暂不可用");
  await context.setOffline(true);
  await expect(cache.getByRole("status")).toContainText("当前离线");
  await expect(cache.getByRole("alert")).toContainText("离线缓存暂不可用");
  await expect(page.getByText("决定是否调整动态规划训练配比", { exact: true })).toBeVisible();
});

test("M4 admission gate distinguishes logged-out from connection failure", async ({ page }) => {
  await page.unroute("**/v1/me");
  await page.route("**/v1/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ login_required: true, authed: false, user: null, principal: null }),
  }));
  await page.route("**/v1/auth/start?*", async (route) => {
    const target = new URL(route.request().url());
    expect(target.searchParams.get("return_to")).toBe("/cockpit?v=projects");
    await route.fulfill({
      status: 302,
      headers: { location: "/cockpit?v=projects&auth_error=cancelled" },
    });
  });
  await page.goto("/cockpit?v=projects");
  await expect(page.getByRole("alert")).toHaveText("你已取消登录；没有任何内容发生变化。");
  await expect(page.getByRole("link", { name: "继续登录" })).toHaveAttribute(
    "href", "/v1/auth/start?return_to=%2Fcockpit%3Fv%3Dprojects",
  );
  await expect(page.getByLabel("账号 ID")).toHaveCount(0);
  await expect(page.getByLabel("密码")).toHaveCount(0);

  await page.unroute("**/v1/me");
  await page.route("**/v1/me", (route) => route.fulfill({ status: 503, contentType: "application/json", body: "{}" }));
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "无法确认当前会话" })).toBeVisible();
  await expect(page.getByText("这是连接故障，不是“未登录”")).toBeVisible();
});

test("SPA fallback and query survive a direct non-root URL", async ({ page }) => {
  await page.goto("/non-existent-spa-route?x=1");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("项目");
  await expect(page).toHaveURL(/\/non-existent-spa-route\?x=1$/);
});

test("390px layout remains usable and keyboard focus is visible", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit");
  await expect(page.getByRole("main").first()).toBeVisible();

  const more = page.getByRole("button", { name: "更多" });
  await expect(more).toBeVisible();
  const box = await more.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.height).toBeGreaterThanOrEqual(44);

  await page.keyboard.press("Tab");
  const focused = page.locator(":focus-visible");
  await expect(focused).toHaveCount(1);
  expect(await focused.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe("none");
});
