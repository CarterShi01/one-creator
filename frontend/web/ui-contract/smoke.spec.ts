import { expect, test, type Locator } from "@playwright/test";
import { m8RoleMapFixture, managedM8TeamTree, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi, teamRosterFromTree } from "./fixtures";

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
  // The top left names the host this page belongs to: in a browser, the address it was opened from.
  await expect(page.getByRole("button", { name: new RegExp(`主机 ${new URL(page.url()).host}`) })).toBeVisible();
  await page.getByRole("button", { name: /builder@example.com.*账户菜单/ }).click();
  await expect(page.getByRole("menuitem", { name: /OC 账户/ })).toHaveAttribute("href", "https://contextoctopus.example/account");
});

test("legacy Account entry paths hand off to the official website and preserve intent", async ({ page }) => {
  await page.route("https://contextoctopus.example/**", (route) => route.fulfill({ contentType: "text/html", body: "<!doctype html><title>Official Account</title><h1>Official Account</h1>" }));
  await page.goto("/app?intent=create-cockpit");
  await expect(page).toHaveURL("https://contextoctopus.example/account?intent=create-cockpit");
  await expect(page.getByRole("heading", { name: "Official Account" })).toBeVisible();
});

test("the shell lists Agent · 项目 · 团队 · 工作 · 自动化 · 主机 and opens on 项目", async ({ page }) => {
  await page.goto("/cockpit");
  const global = page.getByRole("navigation", { name: "业务导航" });
  await expect(global.locator(".oc-application-navigation__domain-row > a > span:first-of-type")).toHaveText(["Agent", "项目", "团队", "工作", "自动化", "主机"]);
  await expect(global.getByRole("link", { name: /消息|工作台/ })).toHaveCount(0);
  // 项目 is the home.
  await expect(page.getByRole("heading", { level: 1, name: "项目", exact: true })).toBeVisible();
  await global.getByRole("button", { name: "展开主机" }).click();
  expect(await global.locator(".oc-application-navigation__sections").first().getByRole("link").allTextContents()).toEqual(["概览", "文件", "成员", "运行状态"]);
  // Agent and 工作 list only their top level; their views are tabs on the page (08-A7).
  await expect(global.getByRole("button", { name: "展开工作" })).toHaveCount(0);
  await expect(global.getByRole("button", { name: "展开Agent" })).toHaveCount(0);
  await global.getByRole("link", { name: "自动化", exact: true }).click();
  await expect(page).toHaveURL(/\?v=automation$/);
  await expect(page.getByRole("heading", { level: 1, name: "中控" })).toBeVisible();
  // The sidebar lists 自动化's pages; the page does not repeat them as tabs.
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "中控" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator('.oc-page-tabs[data-navigation-level="domain"]')).toBeHidden();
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

test("自动化 › 中控 names a router with one sentence and saves its definition as versions", async ({ page }) => {
  const posts: Array<{ path: string; body: unknown }> = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (request.method() === "POST" && url.pathname.startsWith("/v1/automation/")) posts.push({ path: url.pathname, body: request.postDataJSON() });
  });
  await page.goto("/cockpit?v=automation");
  await expect(page.getByRole("heading", { level: 2, name: "三步设好中控" })).toHaveCount(0);
  // The one sentence is shown in full before it is copied, with this OC's MCP endpoint filled in.
  const sentence = page.locator(".oc-hub-connect .oc-hub-sentence p");
  await expect(sentence).toContainText("请把你自己接入我的 OC 并替我值守。");
  await expect(sentence).toContainText("/mcp 添加为名为 oc 的 MCP 服务");
  await expect(sentence).not.toContainText("{endpoint}");
  await page.getByLabel("选一个 Agent").selectOption("openclaw");
  await expect(sentence).toContainText("（openclaw）");
  expect(posts[0]).toEqual({ path: "/v1/automation/seat/intent", body: { agent: "openclaw" } });
  await page.locator(".oc-hub-candidates li").filter({ hasText: "Muse" }).getByRole("button", { name: "设为中控" }).click();
  await expect(page.getByText("已把 Muse 设为中控，它还没来过。")).toBeVisible();
  expect(posts.find((post) => post.path === "/v1/automation/seat")).toEqual({ path: "/v1/automation/seat", body: { client_id: "oc-hand-muse", label: "Muse", agent: "muse" } });
  // The definition is folded under the status; nothing to save until something changes; a save makes version 1.
  await page.getByText(/^说明书（你写给它的话）/).click();
  await expect(page.getByRole("button", { name: "保存", exact: true })).toHaveCount(0);
  await page.getByLabel("方向").fill("这周只做官网改版。");
  await page.getByRole("radio", { name: /先问我/ }).check();
  await page.getByRole("button", { name: "保存", exact: true }).click();
  await expect(page.getByText(/第 1 版/).first()).toBeVisible();
  const saved = posts.find((post) => post.path === "/v1/automation/definition")?.body as Record<string, unknown>;
  expect(saved).toMatchObject({ base_version: 0, direction: "这周只做官网改版。", autonomy: "ask" });
  await page.getByRole("button", { name: "暂停值守" }).click();
  await expect(page.getByText("值守已暂停，所有事直接到你这里。")).toBeVisible();
  await expect(page.getByRole("button", { name: "恢复值守" })).toBeVisible();
  await page.getByRole("button", { name: "更多 ▾" }).click();
  await page.getByRole("menuitem", { name: "取消中控" }).click();
  await page.getByRole("button", { name: "确认取消中控" }).click();
  await expect(page.getByLabel("选一个 Agent")).toBeVisible();
});

test("installed local OC explains that its address is loopback-only", async ({ page }) => {
  await page.unroute("**/v1/system/address");
  await page.route("**/v1/system/address", (route) => route.fulfill({ json: {
    schema: "oc.instance-address/1", managed: true, placement: "local",
    public_host: "127.0.0.1", address_kind: "ip", origin: "http://127.0.0.1:8000",
    pending_host: null,
    certificate: null, last_change: null, can_change: false,
  } }));

  // The old 系统 › 设置 › 访问地址 link lands on 主机 › 概览; a host on this computer has no address to change.
  await page.goto("/cockpit?v=system&system=settings&settings_view=address");
  await expect(page.getByText("只有这台电脑上的应用和 Agent 能访问")).toBeVisible();
  await expect(page.getByRole("button", { name: "修改访问地址" })).toHaveCount(0);
  await expect(page.getByText("http://127.0.0.1:8000", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "查看服务器安装方法" })).toHaveAttribute("href", "https://contextoctopus.example/#linux-headless");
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

  // The old link opens 主机 › 概览 with the address form already open under 位置.
  await page.goto("/cockpit?v=system&system=settings&settings_view=address");
  await expect(page.getByText("你自己的服务器", { exact: true })).toBeVisible();
  await expect(page.getByText("https://203.0.113.10", { exact: true })).toBeVisible();
  await expect(page.getByText("Workbench", { exact: true })).toHaveCount(0);
  await expect(page.getByText(/有效，到期时间.*Let's Encrypt/)).toBeVisible();
  await expect(page.locator(".oc-host-overview dd dd")).toHaveCount(0);

  await page.getByRole("textbox", { name: "换成新的地址" }).fill("oc.example.com");
  await page.getByRole("button", { name: "更换地址" }).click();
  const confirmation = page.getByRole("alertdialog", { name: "把这台主机的地址换成 oc.example.com？" });
  await expect(confirmation).toContainText("项目和数据不受影响");
  await confirmation.getByRole("button", { name: "更换地址" }).click();
  await expect(page.getByRole("heading", { name: "这台主机正在换到新地址" })).toBeVisible();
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

  // Version and automatic update are rows of 主机 › 概览; checking now is confirmed and names the host.
  await page.goto("/cockpit?v=system&system=settings&settings_view=update");
  await expect(page).toHaveURL(/\/cockpit\?v=system$/);
  await expect(page.getByRole("region", { name: "主机概览" })).toContainText("OC 0.4.19");
  await expect(page.getByText("已开启 · 每 6 小时检查一次", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "现在检查" }).click();
  const confirm = page.getByRole("alertdialog", { name: /^更新 .+ 上的 OC？$/ });
  await expect(confirm).toContainText("这台电脑上的 OC 应用不会被更新");
  expect(posts).toBe(0);
  await confirm.getByRole("button", { name: /^更新 .+ 上的 OC$/ }).click();
  await expect(page.getByText("已提交，马上开始检查。")).toBeVisible();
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

test("自动化 › 执行 shows this computer, hosting computers and Tasks as 等你 / 在做 / 排队", async ({ page }) => {
  const pauses: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/work/dispatch/pause") pauses.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=automation&automation_view=running");
  await expect(page.getByRole("heading", { level: 1, name: "执行" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: /^等你 / })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: /^在做 / })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: /^排队 / })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "托管的电脑" })).toBeVisible();
  // A browser cannot host; it says so in one sentence and offers no separate product to install.
  await expect(page.locator(".oc-hosting")).toContainText("托管需要 OC 桌面应用。在装着 Agent 的电脑上打开它，到这一页开启。");
  await expect(page.getByText("任务由托管的电脑领取，或由你让某个 Agent 去领。")).toBeVisible();
  await expect(page.getByText("OC 不启动任何 Agent", { exact: false })).toHaveCount(0);
  const held = page.locator(".oc-running-row").filter({ hasText: "algorithm_practice · 任务 #305" });
  await expect(held.getByRole("link", { name: "algorithm_practice · 任务 #305" })).toHaveAttribute("href", "/cockpit?v=work&task=305");
  await expect(held).toContainText("先复盘哪一道题？");
  await expect(held.getByRole("link", { name: "去回答 →" })).toBeVisible();
  // Lease details live only in the Task's own detail.
  await expect(page.getByText("第几次领取")).toHaveCount(0);
  const project = page.locator(".oc-running-row").filter({ hasText: "algorithm_practice" }).filter({ hasText: "个任务" });
  await expect(project).toContainText("2 个任务");
  await expect(project.getByRole("link", { name: "任务 #306" })).toHaveAttribute("href", /task=306/);
  await expect(page.locator(".oc-running-row").filter({ hasText: "focus" })).toContainText("本项目已暂停派发");
  await page.getByRole("button", { name: "暂停全部派发" }).click();
  await expect(page.getByText("派发已全部暂停", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "恢复全部派发" })).toBeVisible();
  expect(pauses).toEqual([{ paused: true }]);
  await held.getByRole("link", { name: "algorithm_practice · 任务 #305" }).click();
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
  const project = page.locator(".oc-running-row").filter({ hasText: "algorithm_practice" }).filter({ hasText: "个任务" });
  await project.getByRole("button", { name: "暂停本项目" }).click();
  await expect(project).toContainText("本项目已暂停派发");
  await expect(project.getByRole("button", { name: "恢复本项目" })).toBeVisible();
  await expect(page.getByRole("button", { name: "暂停全部派发" })).toBeVisible();
  expect(pauses).toEqual([{ paused: true, project: "algorithm_practice" }]);
});

test("Work filtered by a Project shows one Root per affair and keeps the filter into the dependency graph", async ({ page }) => {
  await page.goto("/cockpit?v=work&project=algorithm_practice");
  await expect(page.getByRole("navigation", { name: "工作视图" })).toHaveCount(0);
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice&task=305/);
  await expect(page.getByRole("heading", { level: 1, name: "DP 状态定义复盘" })).toBeVisible();
  // The explorer's tree places the opened Task under its project and affair; the object has 概况, 内容 and 进展.
  const workTree = page.getByRole("tree", { name: "工作" });
  await expect(workTree.locator('[data-task-row="305"]').first()).toHaveAttribute("aria-selected", "true");
  await expect(workTree.getByRole("treeitem", { name: /algorithm_practice/ })).toHaveAttribute("aria-level", "1");
  await expect(page.getByRole("link", { name: "返回看板" })).toHaveAttribute("href", /v=work&project=algorithm_practice$/);
  await expect(page.locator(".oc-m5-lease")).toBeVisible();
  const root = page.getByRole("article", { name: "DP 状态定义复盘" });
  await expect(root.getByRole("button", { name: "移除 Task 304 依赖" })).toBeVisible();
  await root.getByText("事项说明", { exact: true }).click();
  await expect(root.getByText("目标：完成 DP 状态定义复盘。")).toBeVisible();
  // The graph is the Task's second state; the filter and the tree stay.
  const states = page.getByRole("navigation", { name: "任务的两种看法" });
  await states.getByRole("link", { name: "依赖图" }).click();
  await expect(page).toHaveURL(/v=work&work_view=dag&project=algorithm_practice&task=305$/);
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  await expect(workTree.locator('[data-task-row="305"]').first()).toHaveAttribute("aria-selected", "true");
  await states.getByRole("link", { name: "详情" }).click();
  await expect(page).toHaveURL(/v=work&project=algorithm_practice&task=305$/);
  await expect(states.getByRole("link", { name: "详情" })).toHaveAttribute("aria-current", "page");
});

test("Project page opens one object beside a keyboard-safe project tree", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  // One page: no 概况 / 内容 tabs and no separate directory drawer.
  await expect(page.getByRole("navigation", { name: "项目页面" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "项目目录", exact: true })).toHaveCount(0);
  // One explorer: a back arrow, a search that only filters the tree, and the tree.
  await expect(page.getByRole("link", { name: "返回全部项目" })).toBeVisible();
  const tree = page.getByRole("tree", { name: "项目目录" });
  await expect(tree).toBeVisible();
  await expect(tree.getByRole("treeitem")).not.toHaveCount(0);
  await expect(tree.locator('[role="treeitem"][tabindex="0"]')).toHaveCount(1);
  // The opened project's 概况 is the selected row and the tree's one Tab stop.
  const overview = tree.getByRole("treeitem", { name: "概况" });
  await expect(overview).toHaveAttribute("aria-selected", "true");
  await expect(overview).toHaveAttribute("tabindex", "0");
  const selectedProject = tree.getByRole("treeitem", { name: /algorithm_practice/ });
  await overview.focus();
  await page.keyboard.press("ArrowUp");
  await expect(selectedProject).toBeFocused();
  await page.keyboard.press("ArrowUp");
  // The slug is no longer repeated under the title; it stays in the row's tooltip.
  const learning = tree.getByRole("treeitem", { name: /^学习/ });
  await expect(learning).toHaveAttribute("title", "learning");
  await expect(learning).toBeFocused();
  await expect(learning).toHaveAttribute("tabindex", "0");
  await expect(selectedProject).toHaveAttribute("tabindex", "-1");
  await page.goto("/cockpit?today_view=direction");
  await expect(page).toHaveURL(/\?v=automation$/);
  await page.locator("summary").filter({ hasText: "说明书（你写给它的话）" }).click();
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
  const cards = page.getByRole("list", { name: "全部 Agent" });
  await expect(cards.locator('[data-agent-row="agent-claude-studio"]')).toBeVisible();
  await expect(cards.locator('[data-agent-row="agent-codex-laptop"]')).toBeVisible();
  await cards.locator('[data-agent-row="agent-claude-studio"]').click();
  const agents = page.getByRole("navigation", { name: "Agent 资源" });
  await expect(agents.getByRole("treeitem", { name: /Codex/ })).toBeVisible();
  await page.getByRole("navigation", { name: "Agent 资源" }).getByRole("link", { name: "接入 Agent", exact: true }).click();
  await expect(page).toHaveURL(/\?v=agent&agent_view=connect$/);
  const connect = page.getByRole("article", { name: "接入 Agent" });
  await expect(connect).toBeVisible();
  // With no announced public origin, the setup contract is the OC origin this browser is talking to.
  const origin = new URL(page.url()).origin;
  await expect(connect).toContainText(`${origin}/mcp`);
  await expect(page.getByText("curl -fsSL https://oc.example.test/oc | bash", { exact: true })).toHaveCount(0);
  await expect(page.locator('a[href*="oc.enjoyapier.cloud/setup"]')).toHaveCount(0);
  // 程序访问 was retired (round two): its link lands on 接入新 Agent, whose 已允许 list revokes access.
  await page.goto("/cockpit?v=onboarding&connection_view=programs");
  await expect(page).toHaveURL(/\?v=agent&agent_view=connect$/);
  // 已允许的访问 is folded under the two steps.
  await page.getByText("已允许的访问").click();
  await expect(page.getByRole("region", { name: "已允许" })).toBeVisible();
  await expect(page.getByRole("button", { name: "添加程序访问" })).toHaveCount(0);

  await page.goto("/cockpit?v=system&system=health");
  // 数据源 and 存储 narrow one ledger: a switch at the right end of 运行状态's operations row.
  const kinds = page.getByRole("group", { name: "看哪一类" });
  await kinds.getByRole("button", { name: "存储" }).click();
  await expect(page).toHaveURL(/health_view=storage/);
  await page.getByRole("button", { name: /beijing/ }).click();
  await expect(page.getByRole("article").getByText("mount_ok=true · usage_percent=94")).toBeVisible();
  await expect(kinds.getByRole("button")).toHaveText(["数据源", "存储"]);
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
  await page.locator(".oc-schedule-row").filter({ hasText: "每日复盘" }).click();
  await expect(page).toHaveURL(/job=resident-automation/);
  await page.getByText("它要做的事", { exact: true }).click();
  await expect(page.getByText("复盘今日事实、判断和下一步。")).toBeVisible();
  for (const name of ["立即运行", "暂停", "恢复", "暂停排期", "恢复排期", "设置", "编辑", "删除"]) await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "＋ 安排任务" })).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("Automation with no Provider cannot create or imply an execution host", async ({ page }) => {
  await page.route("**/v1/resident/{providers,automations?*}", (route) => route.fulfill({ json: { schema: "oc.resident-automation-page/1", observed_at: "2026-09-04T12:00:00Z", providers: [], automations: [], partial: false, sources: [] } }));
  await page.goto("/cockpit?v=automation&automation_view=schedules");
  await expect(page.getByText("没有 Agent 报上来的定时。", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "＋ 安排任务" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "立即运行", exact: true })).toHaveCount(0);
});

test("M8 Team lists its members as ranked cards and decides a draft in Review through the single path", async ({ page }) => {
  const decisions: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/team/draft-decision") decisions.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=team");
  await expect(page.getByRole("heading", { level: 1, name: "团队" })).toBeVisible();
  // A candidate waits for the person, so it comes first; the built-in members follow.
  const cards = page.locator(".oc-collection [data-member-row]");
  await expect(cards).toHaveText([/release-check/, /architect|operator/, /architect|operator/]);
  await expect(cards.first()).toContainText("培养中");
  await expect(page.getByRole("navigation", { name: /Role 分区/ })).toHaveCount(0);
  // The first screen has no search box; 来源 narrows the wall.
  await expect(page.getByRole("searchbox", { name: "搜索成员" })).toHaveCount(0);
  await page.getByRole("combobox", { name: "来源" }).click();
  await page.getByRole("option", { name: "内置" }).click();
  await expect(page).toHaveURL(/\?v=team&group=builtin$/);
  await expect(cards).toHaveCount(2);
  const card = page.locator('.oc-resource-review[data-kind="draft"]');
  await expect(card).toContainText("跨来源读取缺少拒绝态证据。");
  await card.getByRole("button", { name: "同意" }).click();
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
  await page.locator('.oc-collection [data-member-row="architect"]').click();
  await expect(page).toHaveURL(/\?v=team&obj=role%3Aarchitect$/);
  await expect(page.getByRole("heading", { level: 1, name: "architect" })).toBeVisible();
  // The roster's description of the member (the accepted node's).
  await expect(page.locator(".oc-team-facts")).toContainText("约束系统边界。");
  const body = page.getByRole("region", { name: "正文与能力" });
  for (const name of ["architecture-review", "source-grounding", "records.read"]) await expect(body.locator(".oc-team-capability", { hasText: name })).toHaveCount(1);
  // Accepted metadata only: no procedure is invented for a Skill.
  await body.locator(".oc-team-capability", { hasText: "source-grounding" }).locator("summary").click();
  await expect(body.getByText("这里只公开了它的摘要。").first()).toBeVisible();
  await page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: "历史版本", exact: true }).click();
  const history = page.locator("#team-history");
  await expect(history).toBeFocused();
  await expect(history.locator("li")).toHaveCount(2);
  await expect(history.locator("li").first()).toContainText("收紧来源核验");
  await history.getByRole("button", { name: "退回到这一版" }).click();
  await history.getByRole("button", { name: "退回", exact: true }).click();
  await expect(history.getByRole("status")).toHaveText("已退回。");
  expect(reverts).toEqual([{ target_revision: "1", reason: "退回成员到第 1 版", node_ids: [expect.stringContaining("architect")] }]);
  await page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: "编辑", exact: true }).click();
  const form = page.getByRole("dialog", { name: "编辑「architect」" });
  await form.getByLabel("正文").fill("先读证据，再核对边界。");
  await form.getByRole("button", { name: "提交草案" }).click();
  await expect(page.getByRole("status").filter({ hasText: "已提交草案，在右侧「等你决定」里决定。" })).toBeVisible();
  expect(drafts).toHaveLength(1);
  expect(drafts[0]!.name).toBe("architect");
  expect(drafts[0]!.body).toContain("schema: oc.team-graph-draft/1\nop: update_profile\nprofile: architect");
  // A member in training has nothing to edit yet.
  await page.goto("/cockpit?v=team&obj=role%3Arelease-check");
  await expect(page.getByRole("heading", { level: 1, name: "release-check" })).toBeVisible();
  await expect(page.getByText("草案「招新：发布检查」通过后成为正式成员。", { exact: false })).toBeVisible();
});

test("M8 Architecture opens Role, Skill and Tool nodes with routing descriptions", async ({ page }) => {
  await page.goto("/cockpit?v=system&system=architecture&role_surface=runtime&role_ref=team%2Farchitect");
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

test("M8 Architecture restores Role deep links and retains ancestors when a member matches search", async ({ page }) => {
  await page.goto("/cockpit?v=system&system=architecture&role_ref=system%2Faccount");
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
  await expect(page.locator('.oc-collection [data-member-row="architect"]')).toBeVisible();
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
  await page.route("**/v1/team/roster", (route) => route.fulfill({ json: teamRosterFromTree(stressed) }));
  await page.goto("/cockpit?v=team");
  const started = Date.now();
  // The page's summary follows its name in the top bar.
  await expect(page.locator("#oc-page-summary")).toContainText("520 个内置", { timeout: 10_000 });
  // The first screen shows one batch and says how many there are.
  await expect(page.locator(".oc-collection [data-member-row]")).toHaveCount(24);
  await expect(page.locator(".oc-collection__more")).toContainText("已显示 24 / 520");
  // Finding one by name happens in the explorer's tree (spec 6.3): open any member, then search.
  await page.locator(".oc-collection [data-member-row]").first().click();
  await page.getByRole("searchbox", { name: "查找成员" }).fill("Role 519");
  const rows = page.getByRole("tree", { name: "团队成员" }).locator("[data-member-row]");
  await expect(rows).toHaveCount(1);
  await rows.click();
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
  await page.goto("/cockpit?v=system&system=architecture");
  const started = Date.now();
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("Role 1099");
  await expect(page.getByRole("treeitem", { name: /System.*system/ })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /Role 1099.*system\/role-1099/ })).toBeVisible();
  expect(Date.now() - started).toBeLessThan(12000);
});

test("M9 Agent domain answers only who can reach the space; running work lives under 自动化", async ({ page }) => {
  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("heading", { level: 1, name: "Agent", exact: true })).toBeVisible();
  // Collection-wide actions live on the compact first-screen ribbon; there are no Agent tabs.
  await expect(page.getByRole("navigation", { name: "Agent 视图" })).toHaveCount(0);
  const ribbon = page.getByRole("toolbar", { name: "功能区" });
  await expect(ribbon.getByRole("button", { name: /接入 Agent/ })).toBeVisible();
  await expect(ribbon.getByRole("button", { name: /看全部 Agent/ })).toBeVisible();
  await expect(ribbon.getByRole("button", { name: /Session 待办/ })).toBeVisible();
  const global = page.getByRole("navigation", { name: "业务导航" });
  await expect(global.getByRole("link", { name: "Agent", exact: true })).toBeVisible();
  const primaryLinks = global.locator(".oc-application-navigation__domain-row > a");
  await expect(primaryLinks.filter({ hasText: /工作台/ })).toHaveCount(0);
  await expect(primaryLinks.filter({ hasText: "自动化" })).toHaveCount(1);
  // One Agent can be renamed or disconnected on its own (round two, 08-C3/C4).
  await page.goto("/cockpit?v=agent&agent=agent-claude-studio");
  const objectRibbon = page.getByRole("toolbar", { name: "功能区" });
  await expect(objectRibbon.getByRole("button", { name: /盘点自己/ })).toBeVisible();
  await expect(objectRibbon.getByRole("button", { name: /^(改名|断开)$/ })).toHaveCount(2);
});

test("M9 an Agent shows its sessions and self-description, and its 归档方案 is decided in Review", async ({ page }) => {
  const decisions: unknown[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/reconciliation/decision") decisions.push(request.postDataJSON());
  });
  await page.goto("/cockpit?v=agent");
  // A filing plan waits for the person, so that Agent leads the restored card wall.
  const agentCards = page.locator(".oc-collection [data-agent-row]");
  await expect(agentCards).toHaveCount(2);
  await expect(agentCards.first()).toContainText("Claude Code · Singapore 2");
  await expect(agentCards.first()).toContainText("待归档");
  await agentCards.first().click();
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
  await card.getByRole("button", { name: "同意" }).click();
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
  // Only an online hosting computer takes work by itself; every other Agent is told by its person.
  await page.locator('[data-agent-row="agent-claude-studio"]').click();
  const tree = page.getByRole("navigation", { name: "Agent 资源" });
  const claude = page.getByRole("article", { name: "Claude Code · Singapore 2" });
  await expect(claude.locator(".oc-object__title .oc-status")).toHaveText("托管中");
  await expect(claude).toContainText("它自己来领");
  await expect(page.getByRole("button", { name: "叫一声" })).toHaveCount(0);
  await expect(page.getByText(/实测响应|定时查看|唤醒方式|随叫随到/)).toHaveCount(0);
  await tree.getByRole("treeitem", { name: /Codex/ }).click();
  const object = page.getByRole("article", { name: "Codex" });
  await expect(object.locator(".oc-object__title .oc-status")).toHaveText("由你提醒");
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
  await expect(lease).toContainText("在右侧「等你决定」里回答");
  const review = page.getByRole("complementary", { name: "改动记录与待决定" });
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
  const ribbon = page.getByRole("toolbar", { name: "功能区" });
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
  await expect(confirm).toContainText("任务会被标记为卡住");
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
  // Nobody holds it: 停止 stays in place, disabled, and says why before anyone presses it (spec 9.6).
  const stop = page.getByRole("toolbar", { name: "功能区" }).locator('[data-action="work/stop"]');
  await expect(stop).toHaveAttribute("aria-disabled", "true");
  await stop.hover();
  await expect(page.locator(".oc-ribbon-hover").filter({ hasText: "现在不能停止" })).toContainText("还没有 Agent 在做这个任务");
});

test("legacy Agent and project Automation links replace into 自动化 › 定时", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=automation");
  await expect(page).toHaveURL(/v=automation&automation_view=schedules$/);
  await expect(page.getByRole("heading", { level: 1, name: "定时" })).toBeVisible();
  await expect(page.getByText("跑在 Agent 自己那边，OC 只显示")).toBeVisible();
  // The sidebar lists 自动化's pages; the page does not repeat them as tabs.
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "定时" })).toHaveAttribute("aria-current", "page");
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
  await page.getByRole("tree", { name: "Agent 资源" }).getByRole("treeitem", { name: /^Codex/ }).click();
  await expect(page).toHaveURL(/agent=agent-codex-laptop/);
  await page.goBack();
  await expect(page).toHaveURL(/agent=agent-claude-studio/);
  await expect(page.getByRole("heading", { level: 1, name: "Claude Code · Singapore 2" })).toBeVisible();
});

test("M5 completes the Project materials reading journey and continues into its Work", async ({ page }) => {
  test.slow();
  await page.goto("/cockpit?v=projects");
  await expect(page.locator(".oc-collection [data-project-row]")).toHaveCount(2);
  await page.locator('.oc-collection [data-project-row="algorithm_practice"]').click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByText("建立可复盘的算法训练闭环。").first()).toBeVisible();
  await page.locator('.oc-explorer [data-resource-path="resources"]').click();
  await page.locator('.oc-explorer [data-resource-path="resources/memory.md"]').click();
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();

  await page.getByRole("link", { name: /^进行中 .* 卡住 .* 可以开始/ }).click();
  await expect(page).toHaveURL(/\/cockpit\?v=work&project=algorithm_practice$/);
  await page.locator('.oc-m5-board [data-task-row="305"]').click();
  await expect(page.locator(".oc-m5-lease")).toContainText("Claude Code · Singapore 2");
  await page.getByRole("navigation", { name: "任务的两种看法" }).getByRole("link", { name: "依赖图" }).click();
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

test("M10 mobile More reaches 主机 with modal focus return", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const more = page.getByRole("button", { name: "更多" });
  const box = await more.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
  await more.click();
  const dialog = page.getByRole("dialog", { name: "更多产品入口" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "关闭更多产品入口" })).toBeFocused();
  await dialog.getByRole("link", { name: /主机/ }).click();
  await expect(page).toHaveURL(/\?v=system$/);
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
  // Back online the banner goes away; freshness is a quiet word in the header again.
  await expect(status.filter({ hasText: "当前离线" })).toHaveCount(0);
  await expect(page.locator(".oc-sync-status").filter({ hasText: "离线" })).toHaveCount(0);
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
