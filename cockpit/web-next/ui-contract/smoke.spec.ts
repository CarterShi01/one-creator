import { expect, test } from "@playwright/test";
import { m5SpacePageFixture, m8RoleMapFixture, m8TeamTreeFixture, m9RuntimeCenterFixture, mockEmptyHome, mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM7AssistantApi, mockM8OperationsApi, mockM9WorkbenchApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockM7AssistantApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
});

test("M1 probe verifies bundle, API, principal and canonical release", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });

  await page.goto("/milestones/m1");

  await expect(page.getByRole("heading", { level: 1, name: "新座舱已经独立点亮。" })).toBeVisible();
  await expect(page.getByText("已连接 · OC App facade")).toBeVisible();
  await expect(page.getByText("founder:e2e")).toBeVisible();
  await expect(page.getByText("通过", { exact: true })).toHaveCount(5);
  await expect(page.getByText("唯一 Cockpit Web 产物")).toBeVisible();
  await expect(page.getByRole("link", { name: "进入主界面" })).toHaveAttribute("href", "/console");
  expect(consoleErrors).toEqual([]);
});

test("official Console gives one clear continuation into a private Workspace", async ({ page }) => {
  await page.goto("/console");
  await expect(page.getByRole("heading", { level: 1, name: "My private brain is ready." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open Workspace", exact: true })).toHaveAttribute(
    "href", "/api/home/cockpits/private-beijing-01/open",
  );
  await expect(page.getByRole("link", { name: "ContextOctopus Console home" })).toHaveAttribute("href", "/console");
  await expect(page.getByRole("button", { name: /builder@example.com account menu/ })).toBeVisible();
  await expect(page.getByLabel("Data custody boundary")).toContainText("Your working data stays on your machine.");
  await expect(page.getByText("Keep the work. Change the agent.", { exact: true })).toBeVisible();
  await expect(page).toHaveTitle("Console · ContextOctopus");
});

test("product site, Console, and Workspace use named cross-surface navigation", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("link", { name: "Workspace", exact: true }).evaluate((link) => link.setAttribute("href", "/cockpit"));
  await page.getByRole("link", { name: "Workspace", exact: true }).click();
  await expect(page).toHaveURL(/\/cockpit$/);
  await expect(page.getByRole("link", { name: "ContextOctopus Workspace home" })).toHaveAttribute("href", "/cockpit");
  const consoleLink = page.getByRole("link", { name: "Console", exact: true });
  await expect(consoleLink).toHaveAttribute("href", "/console");
  await consoleLink.click();
  await expect(page).toHaveURL(/\/console$/);
  await expect(page.getByRole("button", { name: /builder@example.com account menu/ })).toBeVisible();
});

test("Console names the safe next action from the private Workspace signal", async ({ page }) => {
  let status = "offline";
  await page.unroute("**/api/home");
  await page.route("**/api/home", (route) => route.fulfill({ json: {
    schema: "contextoctopus.home/1",
    account: { id: "acct_builder", email: "builder@example.com", display_name: "Private Builder" },
    instances: [{
      id: "private-beijing-01", name: "My private brain", placement: "existing_server",
      status, status_reason: "diagnostic_detail_is_not_user_copy", cockpit_path: "/cockpit", version: "0.1.0",
      last_seen_at: "2026-10-30T08:00:00Z", plan_id: "free", activation_status: "free",
      enabled_components: ["core", "projects", "work", "expert_teams"], components_revision: 1, primary: true,
    }],
    primary_instance_id: "private-beijing-01", next_action: "resume_setup",
    catalog_version: 1, billing_mode: "preview",
  } }));

  await page.goto("/console");
  await expect(page.getByRole("link", { name: /Try Workspace/ })).toHaveAttribute(
    "href", "/api/home/cockpits/private-beijing-01/open",
  );
  await expect(page.getByText("This does not mean your private working data is lost.")).toBeVisible();
  await expect(page.getByText("diagnostic_detail_is_not_user_copy")).toHaveCount(0);

  status = "waiting_for_claim";
  await page.reload();
  await expect(page.getByRole("link", { name: /Continue setup/ })).toHaveAttribute(
    "href", "/api/home/cockpits/private-beijing-01/open",
  );
  await expect(page.getByRole("heading", { name: "Link your private Workspace." })).toBeVisible();

  status = "needs_attention";
  await page.reload();
  await expect(page.getByRole("link", { name: /Review Workspace/ })).toHaveAttribute(
    "href", "/api/home/cockpits/private-beijing-01/open",
  );
  await expect(page.getByRole("heading", { name: "Your Workspace needs attention." })).toBeVisible();
});

test("mobile Console keeps the data-custody explanation in reading order", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/console");

  const strip = page.getByLabel("Data custody boundary");
  const positions = await Promise.all([
    strip.locator(":scope > span").boundingBox(),
    strip.locator(":scope > div").nth(0).boundingBox(),
    strip.locator(":scope > i").boundingBox(),
    strip.locator(":scope > div").nth(1).boundingBox(),
    strip.locator(":scope > em").boundingBox(),
  ]);
  expect(positions.every(Boolean)).toBe(true);
  expect(positions.map((box) => Math.round(box!.y))).toEqual(
    [...positions].sort((left, right) => left!.y - right!.y).map((box) => Math.round(box!.y)),
  );
});

test("legacy application entry converges on Console and preserves safe intent", async ({ page }) => {
  await page.goto("/app?intent=create-cockpit#source=legacy");
  await expect(page).toHaveURL(/\/console\?intent=create-cockpit#source=legacy$/);
  await expect(page.getByRole("heading", { name: "Where should your Workspace run?" })).toBeVisible();
});

test("an existing Account can add a Workspace without leaving Console", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("button", { name: "Add another" }).click();
  await expect(page).toHaveURL(/\/console\?intent=create-cockpit$/);
  await expect(page.getByRole("heading", { name: "Where should your Workspace run?" })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/console$/);
  await expect(page.getByRole("link", { name: "Open Workspace", exact: true })).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("heading", { name: "Where should your Workspace run?" })).toBeVisible();
  await page.getByRole("button", { name: "Back to Your Workspace" }).click();
  await expect(page).toHaveURL(/\/console$/);
  await expect(page.getByRole("link", { name: "Open Workspace", exact: true })).toBeVisible();
});

test("official Console explains an expired sign-in and starts a clean retry", async ({ page }) => {
  await page.unroute("**/api/home");
  await page.route("**/api/home", (route) => route.fulfill({
    status: 401,
    json: {
      error: "official_session_required",
      login_url: "/api/auth/start?return_to=%2Fconsole",
    },
  }));
  await page.goto("/console?auth_error=sign_in_expired");
  await expect(page.getByRole("heading", { name: "That sign-in attempt expired." })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("Start a fresh secure sign-in to continue.");
  await expect(page.getByText(/Google or your email/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Continue securely" })).toHaveAttribute(
    "href", "/api/auth/start?return_to=%2Fconsole",
  );
});

test("secure Account flow preserves the exact Workspace setup intent", async ({ page }) => {
  await page.unroute("**/api/home");
  await page.route("**/api/home", (route) => route.fulfill({
    status: 401,
    json: {
      error: "official_session_required",
      login_url: "/api/auth/start?return_to=%2Fconsole",
    },
  }));
  await page.goto("/console?intent=create-cockpit&auth_error=cancelled");
  await expect(page.getByRole("link", { name: "Continue securely" })).toHaveAttribute(
    "href", "/api/auth/start?return_to=%2Fconsole%3Fintent%3Dcreate-cockpit",
  );
});

test("a new Account chooses placement once and gets one trusted installation path", async ({ page }) => {
  await mockEmptyHome(page);
  await page.goto("/console");
  await expect(page.getByRole("heading", { name: "Where should your Workspace run?" })).toBeVisible();
  await expect(page.getByText(/Same private product, wherever it runs/)).toBeVisible();

  await page.getByRole("button", { name: "Choose New cloud server" }).click();
  await expect(page.getByRole("heading", { name: "Install your private Workspace." })).toBeVisible();
  await expect(page.getByText("You own the cloud account and bill")).toBeVisible();
  await expect(page.getByRole("link", { name: /Open cloud provider/ })).toHaveAttribute(
    "href", "https://marketplace.digitalocean.com/apps/contextoctopus",
  );
  await expect(page.getByText(/No cloud password/)).toBeVisible();
  await page.getByRole("button", { name: "Change location" }).click();

  await page.getByRole("button", { name: "Choose This computer" }).click();
  await expect(page.getByRole("heading", { name: "Install your private Workspace." })).toBeVisible();
  await expect(page.getByText("Run the installer", { exact: true })).toBeVisible();
  await expect(page.getByText(/No cloud password/)).toBeVisible();
  await expect(page.getByText("contextoctopus-installer install --target local")).toBeVisible();
});

test("preview upgrade confirms one Instance and reaches signed activation without a charge", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("button", { name: "Explore Personal Pro" }).click();
  const dialog = page.getByRole("dialog", { name: "Unlock deeper personal automation." });
  await expect(dialog.getByText("PREVIEW BILLING — NO CHARGE")).toBeVisible();
  await expect(dialog).toContainText("My private brain");
  await expect(dialog).toContainText("$19 / month");
  await dialog.getByRole("button", { name: "Continue with preview" }).click();
  await expect(dialog.getByRole("button", { name: "Complete preview purchase" })).toBeVisible();
  await dialog.getByRole("button", { name: "Complete preview purchase" }).click();
  await expect(page.getByRole("heading", { name: "Personal Pro is purchased." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Personal Pro is ready." })).toBeVisible();
  await page.getByRole("button", { name: "Return to Console" }).click();
  await expect(page.getByText("Personal Pro", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Explore Personal Pro" })).toHaveCount(0);
});

test("one-time Workspace claim stays out of request URLs and needs one ownership confirmation", async ({ page }) => {
  const requestedUrls: string[] = [];
  page.on("request", (request) => requestedUrls.push(request.url()));
  await page.goto("/console#claim=ABCD-EFGH");
  await expect(page).toHaveURL(/\/console$/);
  await expect(page.getByRole("heading", { name: "Connect this Workspace." })).toBeVisible();
  await expect(page.getByText("New private brain").first()).toBeVisible();
  await expect(page.getByText("abababababababab…").first()).toBeVisible();
  expect(requestedUrls.some((url) => url.includes("ABCD-EFGH"))).toBe(false);
  await page.getByRole("button", { name: /Connect Workspace/ }).click();
  await expect(page.getByRole("heading", { name: "My private brain is ready." })).toBeVisible();
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("contextoctopus.pendingClaim"))).toBe(null);
});

test("Component preferences focus navigation without deleting or bundling Plan", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("button", { name: "Manage" }).click();
  const dialog = page.getByRole("dialog", { name: "Keep only what you use." });
  await expect(dialog.getByLabel("Core")).toBeChecked();
  await expect(dialog.getByLabel("Core")).toBeDisabled();
  await dialog.getByLabel("Work").uncheck();
  await dialog.getByLabel("Expert Teams").uncheck();
  await expect(dialog).toContainText("never deletes Projects, Work, Expert Teams, or history");
  await expect(dialog).toContainText("Plan and Components are separate");
  await dialog.getByRole("button", { name: "Save Component view" }).click();
  await expect(page.getByText("Core · Projects")).toBeVisible();

  await page.goto("/cockpit?v=map&kind=projects");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await expect(navigation.getByRole("link", { name: /消息/ })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: /团队/ })).toHaveCount(0);
  await expect(navigation.getByRole("link", { name: /空间/ })).toBeVisible();
  await expect(navigation.getByRole("link", { name: /系统/ })).toBeVisible();

  await page.goto("/cockpit?v=workbench");
  await expect(page.getByRole("heading", { name: "Work is hidden in this Workspace." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Manage Components in Console" })).toHaveAttribute("href", "/console");
});

test("Space routes to Expert Teams when Projects is hidden", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("button", { name: "Manage" }).click();
  const dialog = page.getByRole("dialog", { name: "Keep only what you use." });
  await dialog.getByLabel("Projects").uncheck();
  await dialog.getByLabel("Work").uncheck();
  await dialog.getByRole("button", { name: "Save Component view" }).click();

  await page.goto("/cockpit?v=onboarding");
  const navigation = page.getByRole("navigation", { name: "业务导航" });
  await navigation.getByRole("link", { name: /空间/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=team$/);
  await expect(page.getByText("2 / 2 Roles").first()).toBeVisible();
});

test("M6 shell exposes six primary destinations and keeps Notebook inside Space", async ({ page }) => {
  await page.goto("/cockpit");
  const global = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["消息", "聊天", "自动化", "工作台", "空间", "系统"]) {
    await expect(global.getByRole("link", { name: new RegExp(label) })).toBeVisible();
  }
  await expect(page.getByRole("heading", { level: 1, name: "待我处理" })).toBeVisible();
  await global.getByRole("button", { name: "展开系统" }).click();
  expect(await global.locator(".oc-application-navigation__sections").first().getByRole("link").allTextContents()).toEqual(["接入与权限", "信息集成", "健康", "基础设施"]);
  await global.getByRole("link", { name: /空间/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
  await expect(page.getByRole("heading", { level: 1, name: "项目" })).toBeVisible();
  await expect(global.locator("li[data-current=true] .oc-application-navigation__sections a")).toHaveText(["项目", "团队", "笔记", "架构"]);
  await page.goBack();
  await expect(page).toHaveURL(/\/cockpit$/);
  await expect(page.getByRole("heading", { level: 1, name: "待我处理" })).toBeVisible();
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
    Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: { ready: Promise.resolve({ pushManager: manager }) } });
  });
  const id = `nsub_${"b".repeat(32)}`;
  const summary = { subscription_id: id, enabled: true, minimum_severity: "high", quiet_start: "22:00", quiet_end: "08:00", timezone: "Asia/Shanghai", target_path: "/" as const, created_at: "2026-09-15T00:00:00Z", updated_at: "2026-09-15T00:00:00Z", last_success_at: null, last_failure_at: null };
  let rows: typeof summary[] = [];
  await page.unroute("**/api/notifications/capabilities");
  await page.unroute("**/api/notifications/subscriptions");
  await page.route("**/api/notifications/capabilities", (route) => route.fulfill({ json: { ok: true, configured: true, public_key: "B" + "A".repeat(86), minimum_severities: ["high", "critical"] } }));
  await page.route("**/api/notifications/subscriptions", async (route) => {
    if (route.request().method() === "POST") { rows = [summary]; return route.fulfill({ status: 201, json: { ok: true, created: true, subscription: summary } }); }
    return route.fulfill({ json: { ok: true, subscriptions: rows } });
  });
  await page.route(`**/api/notifications/subscriptions/${id}`, async (route) => {
    if (route.request().method() === "DELETE") { rows = []; return route.fulfill({ json: { ok: true, deleted: true } }); }
    const changes = route.request().postDataJSON() as Partial<typeof summary>;
    rows = [{ ...summary, ...changes }];
    return route.fulfill({ json: { ok: true, subscription: rows[0] } });
  });
  await page.route("**/api/notifications/test", (route) => route.fulfill({ json: { ok: true, delivered: true } }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "关键事项通知" })).toBeVisible();
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushSubscribed?: boolean }).__pushSubscribed))).toBe(false);
  await page.getByRole("button", { name: "在这台 iPhone 开启通知" }).click();
  await expect(page.getByText("这台设备已连接关键事项通知。")).toBeVisible();
  await expect(page.getByLabel("手机通知").getByText("已连接", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushPermissionRequested?: boolean }).__pushPermissionRequested))).toBe(true);
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushSubscribed?: boolean }).__pushSubscribed))).toBe(true);
  await page.getByRole("button", { name: "发送测试通知" }).click();
  await expect(page.getByText("测试通知已发出，请查看通知中心。")).toBeVisible();
  await page.getByRole("button", { name: "关闭此设备通知" }).click();
  await expect(page.getByText("这台设备的通知已关闭。")).toBeVisible();
  expect(await page.evaluate(() => Boolean((window as typeof window & { __pushUnsubscribed?: boolean }).__pushUnsubscribed))).toBe(true);
});

test("Workbench starts a Project Session without creating a Task", async ({ page }) => {
  let request: Record<string, unknown> | null = null;
  await page.unroute("**/api/runtime/project-sessions");
  await page.route("**/api/runtime/project-sessions", async (route) => {
    request = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.project-session-start/1", deduped: false,
      session: { ref: "project-session-new", title: null, status: "idle" },
      context: { kind: "project", project: "algorithm_practice", task_id: null,
        workspace_ref: "workspace://fixture", machine_ref: "machine://core", agent_ref: "agent://founder" },
    }) });
  });
  await page.goto("/cockpit?v=workbench");
  await page.getByRole("button", { name: "开始新工作" }).click();
  const dialog = page.getByRole("dialog", { name: "开始新工作" });
  await dialog.getByLabel("Project").selectOption("algorithm_practice");
  await expect(dialog.getByLabel("Workspace").locator("option")).toHaveCount(3);
  await dialog.getByLabel("Workspace").selectOption("workspace://fixture-alt");
  await expect(dialog.getByLabel("Agent")).toHaveValue("agent://founder");
  await expect(dialog.getByText("本次使用所选 Workspace · 不创建 Task")).toBeVisible();
  await dialog.getByRole("button", { name: "进入工作现场" }).click();
  await expect(page).toHaveURL(/workbench=execution&session=project-session-new/);
  expect(request).toMatchObject({
    project: "algorithm_practice", workspace_ref: "workspace://fixture-alt",
    provider_agent_ref: "agent://founder",
  });
  expect(request).not.toHaveProperty("task_id");
});

test("Workbench keeps every Project visible and explains unavailable Workspace bindings", async ({ page }) => {
  const pending = structuredClone(m9RuntimeCenterFixture);
  (pending.projects as unknown as Array<Record<string, unknown>>).push({
    project: "one-creator", session_ready: false, enabled: false,
    max_concurrency: 1, default_runner_ref: null, revision: 0, workspace: null,
  });
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify(pending),
  }));
  await page.unroute("**/api/runtime/workspaces?*");
  await page.route("**/api/runtime/workspaces?*", (route) => {
    const selected = new URL(route.request().url()).searchParams.get("project");
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      count: 1, next_cursor: null, workspaces: selected === "one-creator" ? [{
        workspace_ref: "workspace://one-creator", machine_ref: "machine://core",
        workspace: "/srv/projects/one-creator", project: "one-creator",
        verification: "observed", lifecycle_state: "active", availability: "available",
        eligible: false, observed_by: "oc-agent", revision: 1,
        first_seen_at: "2026-09-04T13:00:00+08:00", last_seen_at: "2026-09-04T14:00:00+08:00",
      }] : [],
    }) });
  });
  await page.goto("/cockpit?v=workbench");
  await page.getByRole("button", { name: "开始新工作" }).click();
  const dialog = page.getByRole("dialog", { name: "开始新工作" });
  await expect(dialog.getByLabel("Project").locator('option[value="one-creator"]')).toHaveCount(1);
  await dialog.getByLabel("Project").selectOption("one-creator");
  await expect(dialog.getByText("这个 Project 暂无可用 Workspace", { exact: true })).toBeVisible();
  await expect(dialog.getByText("已登记，尚未完成绑定", { exact: true })).toBeVisible();
  await expect(dialog.getByLabel("Workspace")).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "进入工作现场" })).toBeDisabled();
});

test("Workbench explains an unavailable Agent source instead of looking empty or inert", async ({ page }) => {
  const unavailable = structuredClone(m9RuntimeCenterFixture);
  unavailable.partial = true;
  unavailable.sources.omnigent = {
    availability: "unavailable", observed_at: unavailable.observed_at,
    error: { code: "provider_unavailable", message: "Omnigent auth file has no usable credential" },
  };
  unavailable.resources.agents = [];
  unavailable.resources.hosts = [];
  unavailable.sessions = [];
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(unavailable) }));
  await page.goto("/cockpit?v=workbench");
  await expect(page.getByText("运行凭证不可用，Agent 与历史现场暂时无法读取。", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "开始新工作" }).click();
  const dialog = page.getByRole("dialog", { name: "开始新工作" });
  await expect(dialog.getByLabel("Agent")).toBeDisabled();
  await expect(dialog.getByText("Agent 运行服务暂不可用", { exact: true }).last()).toBeVisible();
  await expect(dialog.getByRole("button", { name: "进入工作现场" })).toBeDisabled();
});

test("Project Work shows one Root per affair and keeps DAG execution in the same Project", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work");
  await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
  await page.getByRole("button", { name: /任务 #305.*DP 状态定义复盘/ }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305/);
  await expect(page.getByRole("heading", { name: "DP 状态定义复盘" })).toBeVisible();
  await expect(page.getByText("ATTEMPT / SESSION")).toHaveCount(0);
  await page.getByRole("button", { name: "进入执行 DAG · 3 个 Task →" }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=dag&task=305/);
  await expect(page.locator('.oc-m5-dag-frame[data-state="ready"]')).toBeVisible();
  const rootTask = page.locator(".oc-m5-task-detail");
  await expect(rootTask.getByText("执行 TASK #305 · 最终集成", { exact: true })).toBeVisible();
  await expect(rootTask.getByText("#304", { exact: true })).toBeVisible();
  await expect(rootTask.getByText("最终汇点", { exact: true })).toBeVisible();
  await rootTask.getByText("事项说明", { exact: true }).click();
  await expect(rootTask.getByText("目标：完成 DP 状态定义复盘。")).toBeVisible();
  await page.getByRole("navigation", { name: "工作视图" }).getByRole("link", { name: "看板" }).click();
  await expect(page).toHaveURL(/kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305/);
  await expect(page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "工作" })).toHaveAttribute("aria-current", "page");
});

test("Project workspace keeps one three-page model and a keyboard-safe mobile directory", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice");
  const pages = page.getByRole("navigation", { name: "项目页面" });
  await expect(pages.getByRole("link")).toHaveText(["概况", "内容", "工作"]);
  await expect(page.getByRole("navigation", { name: "概况视图" }).getByRole("link")).toHaveText(["状态", "意图"]);
  await expect(page.getByRole("navigation", { name: "项目材料" })).toHaveCount(0);
  const trigger = page.getByRole("button", { name: "项目目录", exact: true });
  await trigger.click();
  const directory = page.getByRole("dialog", { name: "项目目录" });
  await expect(directory).toBeVisible();
  const tree = page.getByRole("tree", { name: "项目目录" });
  await expect(tree).toBeVisible();
  await expect(tree.getByRole("treeitem")).not.toHaveCount(0);
  const selectedProject = tree.getByRole("treeitem", { name: /algorithm_practice/ });
  await expect(selectedProject).toHaveAttribute("aria-current", "page");
  await selectedProject.focus();
  await page.keyboard.press("ArrowUp");
  await expect(tree.getByRole("treeitem", { name: /学习.*learning/ })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await expect(directory).toHaveCount(0);
  await expect(tree).toBeHidden();
});

test("Project Task creation reads focused automation readiness instead of Runtime Center", async ({ page }) => {
  let runtimeCenterReads = 0;
  let readinessReads = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/runtime-center") runtimeCenterReads += 1;
  });
  await page.unroute("**/api/projects/*/automation-readiness");
  await page.route("**/api/projects/algorithm_practice/automation-readiness", (route) => {
    readinessReads += 1;
    return route.fulfill({ json: {
      schema_version: "oc.project-automation-readiness/1", observed_at: m9RuntimeCenterFixture.observed_at,
      project: "algorithm_practice", policy: m9RuntimeCenterFixture.projects[0],
      runner: m9RuntimeCenterFixture.runners[0], ready: true,
    } });
  });

  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work");
  await page.getByRole("button", { name: "＋ 新建任务" }).click();
  await page.getByLabel("推进方式").selectOption("automatic");
  await expect(page.getByText("创建后由这个项目的默认机器与 Agent 自动执行。", { exact: true })).toBeVisible();
  expect(readinessReads).toBe(1);
  expect(runtimeCenterReads).toBe(0);
});

test("M6 Messages separates external information and records Message disposition", async ({ page }) => {
  await page.goto("/");
  const views = page.getByRole("navigation", { name: "消息视角" });
  await views.getByRole("link", { name: "外部消息" }).click();
  await expect(page).toHaveURL(/today_view=external/);
  await expect(page.getByRole("heading", { level: 1, name: "外部消息" })).toBeVisible();
  await expect(page.getByText("Information Hermes · InfoInteractionOfficer")).toBeVisible();
  await page.getByRole("button", { name: /外部信息摘要等待确认/ }).click();
  await expect(page).toHaveURL(/msg=info_fixture/);
  await expect(page.getByRole("button", { name: "交给 Officer 处理" })).toBeVisible();
  await views.getByRole("link", { name: "待我处理" }).click();
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await page.getByRole("button", { name: /决定是否调整动态规划训练配比/ }).click();
  await expect(page).toHaveURL(/msg=msg_0123456789abcdef01234567/);
  await page.getByRole("button", { name: "标记已读" }).click();
  await expect(page.getByText("READ", { exact: true })).toBeVisible();
  await page.getByRole("navigation", { name: "消息视角" }).getByRole("link", { name: /状态更新/ }).click();
  await expect(page.getByText("当前筛选下没有待处理事项。")).toBeVisible();
});

test("legacy Project Resources and Notebook retrieve original bodies on demand", async ({ page }) => {
  // This journey crosses two independently loaded reading surfaces and opens
  // both Project and Notebook trees; keep its assertions strict while giving
  // the complete multi-surface path a matching lifecycle budget.
  test.setTimeout(60_000);
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=resources&path=resources");
  await page.getByRole("button", { name: /^文件 memory\.md/ }).click();
  await expect(page).toHaveURL(/doc=project%3A%2F%2Falgorithm_practice%2Fcontext%2Fresources%2Fmemory.md/);
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
  await page.goto("/cockpit?v=notebook&notebook=source");
  await expect(page.getByRole("heading", { name: "笔记", exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("notebook")).toBe("source");
  await expect(page.getByRole("navigation", { name: "笔记三级导航" })).toHaveCount(0);
  await page.getByRole("button", { name: "用 Notebook Hermes" }).click();
  await expect(page).toHaveURL(/notebook=agent/);
  await expect(page.getByRole("heading", { name: "Notebook Hermes" })).toBeVisible();
  await expect(page.getByText("仅经 OC MCP · notebook ↔ team/notebook-editor · 15 分钟 Git 同步")).toBeVisible();
  await page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "笔记", exact: true }).click();
  expect(new URL(page.url()).searchParams.get("notebook")).toBe("source");
  const inbox = page.getByRole("treeitem", { name: /inbox.*1/ });
  await expect(inbox).toHaveAttribute("aria-expanded", "false");
  await inbox.click();
  await page.getByRole("treeitem", { name: /dp-review.md/ }).click();
  await expect(page.getByText("原始复盘：先写状态含义，再推转移。")).toBeVisible();
});

test("Notebook canonicalizes an incomplete route to the explicit source view", async ({ page }) => {
  await page.goto("/cockpit?v=notebook");
  await expect.poll(() => new URL(page.url()).searchParams.get("notebook")).toBe("source");
  await expect(page.getByRole("heading", { name: "笔记", exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "笔记", exact: true })).toHaveAttribute("aria-current", "page");
  await page.reload();
  expect(new URL(page.url()).searchParams.get("notebook")).toBe("source");
  await expect(page.getByRole("heading", { name: "笔记", exact: true })).toBeVisible();
});

test("M6 System issues one-time admission and distinguishes health states", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/cockpit?v=onboarding");
  await expect(page.getByRole("heading", { level: 1, name: "机器与 Agent" })).toBeVisible();
  const machines = page.getByRole("table", { name: "机器与 Agent 状态" });
  await expect(machines.getByText("Singapore 2", { exact: true })).toBeVisible();
  await expect(machines.getByText("Beijing", { exact: true })).toBeVisible();
  await expect(machines.getByText("Pi", { exact: true })).toHaveCount(2);
  await page.getByRole("navigation", { name: "接入与权限工作视角" }).getByRole("link", { name: "接入新机器" }).click();
  await expect(page).toHaveURL(/connection_view=add/);
  await page.reload();
  await expect(page.getByRole("heading", { name: "给 Agent 发一句话" })).toBeVisible();
  await expect(page.getByText("请按照 https://oc.enjoyapier.cloud/setup 把当前 Agent 和这台机器接入 OC。", { exact: true })).toBeVisible();
  await page.getByText("其他安装方式", { exact: true }).click();
  await expect(page.getByText("curl -fsSL https://oc.example.test/oc | bash", { exact: true })).toBeVisible();
  await page.getByRole("navigation", { name: "接入与权限工作视角" }).getByRole("link", { name: "程序访问" }).click();
  await expect(page).toHaveURL(/connection_view=programs/);
  await expect(page.getByRole("table", { name: "程序访问凭据" }).getByText("Codex", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "添加程序访问" }).click();
  await page.getByLabel("连接名称").fill("runner-02");
  await page.getByRole("button", { name: "创建一次性配置" }).click();
  await expect(page.getByText("runner-02 的一次性配置")).toBeVisible();
  await expect(page.getByText(/fixture-secret/)).toBeVisible();

  await page.goto("/cockpit?v=onboarding&system=health");
  await expect(page.getByText("runner authority unreachable").first()).toBeVisible();
  await page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link", { name: /存储/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "存储健康" })).toBeVisible();
  await page.getByRole("button", { name: /beijing/ }).click();
  await expect(page.getByRole("article").getByText("mount_ok=true · usage_percent=94")).toBeVisible();
  await page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link", { name: "连接诊断" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "连接诊断" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Singapore 2" })).toBeVisible();
});

test("Notebook and Project Resources preserve 390px list-to-reader navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=notebook&notebook=source");
  await page.getByRole("treeitem", { name: /inbox.*1/ }).click();
  await page.getByRole("treeitem", { name: /dp-review.md/ }).click();
  await expect(page.getByText("原始复盘：先写状态含义，再推转移。")).toBeVisible();
  await page.getByRole("button", { name: "← 返回索引" }).click();
  await expect(page.getByLabel("查找人的笔记")).toBeVisible();
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=resources&path=resources&doc=project%3A%2F%2Falgorithm_practice%2Fcontext%2Fresources%2Fmemory.md");
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
  const layout = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, offenders: [...document.querySelectorAll<HTMLElement>("body *")].filter((element) => element.getBoundingClientRect().right > document.documentElement.clientWidth + 1).slice(0, 8).map((element) => ({ tag: element.tagName, className: element.className, right: element.getBoundingClientRect().right, width: element.getBoundingClientRect().width })) }));
  expect(layout.width, JSON.stringify(layout.offenders)).toBeLessThanOrEqual(layout.client);
});

test("M7 Chat restores a Session deep link and completes one cursor-bound SSE turn", async ({ page }) => {
  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  await expect(page.getByText("已有回答保留在原生 Session。")).toBeVisible();
  await expect(page.getByText("INTERNAL_SYSTEM_PROMPT_MUST_NOT_RENDER_AS_USER")).toHaveCount(0);
  await expect(page.getByText("INTERNAL_CONTEXTURE_RESULT_MUST_NOT_RENDER_AS_USER")).toHaveCount(0);
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await composer.fill("请给出当前判断");
  await composer.press("Enter");
  await expect(page.getByText("先验证流式链路，", { exact: true })).toBeVisible();
  await expect(page.getByText("再触发自动化。", { exact: true })).toBeVisible();
  await page.getByText("推理过程", { exact: true }).click();
  await expect(page.getByText("先从 OC 的 Contexture 入口发现与任务相关的权威上下文。")).toBeVisible();
  const trace = page.locator("[aria-label='执行轨迹']");
  await expect(trace.getByText("3 步 · 1250 tokens", { exact: true })).toBeVisible();
  await expect(trace.getByText("发现 OC 能力入口", { exact: true })).toBeVisible();
  await expect(trace.getByText("打开 OC 上下文", { exact: true })).toBeVisible();
  await expect(trace.getByText("读取或执行 OC 能力", { exact: true })).toBeVisible();
  const discover = trace.locator("details").filter({ hasText: "发现 OC 能力入口" });
  await discover.locator("summary").click();
  await expect(discover.getByText("mcp_oc_app_contexture_discover · tool-discover", { exact: true })).toBeVisible();
  await expect(discover.getByText("112 字符 · 已截断", { exact: true })).toBeVisible();
  await expect(discover.getByText("840 字符 · 已截断", { exact: true })).toBeVisible();
  const liveOrder = await page.locator(".oc-m7-turn-timeline > *").evaluateAll((nodes) => nodes.map((node) => {
    if (node.classList.contains("oc-m7-reasoning")) return "reasoning";
    if (node.classList.contains("oc-m7-message")) return `message:${node.querySelector("p")?.textContent ?? ""}`;
    return `tool:${node.querySelector(".oc-m7-tool summary strong")?.textContent ?? ""}`;
  }));
  expect(liveOrder).toEqual([
    "reasoning",
    "message:先验证流式链路，",
    "tool:发现 OC 能力入口",
    "tool:打开 OC 上下文",
    "tool:读取或执行 OC 能力",
    "message:再触发自动化。",
  ]);
  await expect(page.getByText("interrupted, not complete")).toHaveCount(0);

  await page.reload();
  await expect(page.getByText("再触发自动化。", { exact: true })).toBeVisible();
  const restoredOrder = await page.locator(".oc-m7-transcript > .oc-m7-message, .oc-m7-transcript > .oc-m7-reasoning, .oc-m7-transcript > .oc-m7-execution-trace").evaluateAll((nodes) => nodes.map((node) => {
    if (node.classList.contains("oc-m7-reasoning")) return "reasoning";
    if (node.classList.contains("oc-m7-message")) return `message:${node.querySelector("p")?.textContent ?? ""}`;
    return `tool:${node.querySelector(".oc-m7-tool summary strong")?.textContent ?? ""}`;
  }));
  expect(restoredOrder).toEqual([
    "message:请给出当前判断",
    "reasoning",
    "message:先验证流式链路，",
    "tool:发现 OC 能力入口",
    "tool:打开 OC 上下文",
    "tool:读取或执行 OC 能力",
    "message:再触发自动化。",
  ]);
  const restoredDiscover = page.getByLabel("历史执行步骤").first();
  await restoredDiscover.locator("summary").click();
  await expect(restoredDiscover.getByText("project → tasks", { exact: true })).toBeVisible();
});

test("M7 mobile speech fills an editable draft without bypassing Hermes and plays a completed reply", async ({ page }) => {
  await page.addInitScript(() => {
    class FixtureMediaRecorder {
      static isTypeSupported() { return true; }
      state = "inactive";
      mimeType: string;
      ondataavailable: ((event: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(_stream: MediaStream, options?: { mimeType?: string }) { this.mimeType = options?.mimeType ?? "audio/mp4"; }
      start() { this.state = "recording"; }
      stop() { this.state = "inactive"; this.ondataavailable?.({ data: new Blob(["voice"], { type: this.mimeType }) }); this.onstop?.(); }
    }
    class FixtureAudio {
      onended: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(_url: string) {}
      play() { return Promise.resolve(); }
      pause() {}
    }
    class FixtureAudioContext {
      decodeAudioData() {
        return Promise.resolve({
          numberOfChannels: 1,
          sampleRate: 48_000,
          getChannelData: () => new Float32Array([0, 0.25, -0.25, 0]),
        });
      }
      close() { return Promise.resolve(); }
    }
    Object.defineProperty(window, "MediaRecorder", { configurable: true, value: FixtureMediaRecorder });
    Object.defineProperty(window, "Audio", { configurable: true, value: FixtureAudio });
    Object.defineProperty(window, "AudioContext", { configurable: true, value: FixtureAudioContext });
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) } });
  });
  let hermesTurns = 0;
  let synthesis = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/api/assistant/turns")) hermesTurns += 1;
    if (request.url().endsWith("/api/speech/synthesis")) synthesis += 1;
  });
  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  await page.getByLabel("语音识别与播报语言").selectOption("zh");
  await page.getByRole("button", { name: "● 语音" }).click();
  await expect(page.getByText(/录音 0:00/)).toBeVisible();
  await page.getByRole("button", { name: "停止录音" }).click();
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await expect(composer).toHaveValue("来自语音的可编辑文字");
  expect(hermesTurns).toBe(0);
  const speak = page.getByRole("button", { name: "AI 播报这条 Hermes 回复" }).first();
  await speak.click();
  await expect(page.getByRole("button", { name: "暂停这条 Hermes 回复" }).first()).toBeVisible();
  expect(synthesis).toBe(1);
});

test("Mobile Next searches and switches recent chats, starts fresh, and plays an OC reply", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    class FixtureAudio {
      onended: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(_url: string) {}
      play() { return Promise.resolve(); }
      pause() {}
    }
    Object.defineProperty(window, "Audio", { configurable: true, value: FixtureAudio });
  });
  let synthesis = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/api/speech/synthesis")) synthesis += 1;
  });
  await page.goto("/m/chat");
  await expect(page.getByRole("heading", { level: 1, name: "M7 验证会话" })).toBeVisible();
  await expect(page.getByText("INTERNAL_SYSTEM_PROMPT_MUST_NOT_RENDER_AS_USER")).toHaveCount(0);
  await expect(page.getByText("INTERNAL_CONTEXTURE_RESULT_MUST_NOT_RENDER_AS_USER")).toHaveCount(0);
  const speak = page.getByRole("button", { name: "播报这条 OC 回复" }).first();
  await speak.click();
  await expect(page.getByRole("button", { name: "暂停这条 OC 回复" }).first()).toBeVisible();
  expect(synthesis).toBe(1);

  await page.getByRole("button", { name: "打开最近聊天" }).click();
  const recent = page.getByRole("dialog", { name: "最近聊天" });
  await expect(recent).toBeVisible();
  if (process.env.OC_CAPTURE_LAYOUT === "1") await page.screenshot({ path: "test-results/layout-mobile-recent-chats.png", fullPage: true });
  await expect(recent.getByRole("button", { name: /M7 验证会话/ })).toHaveAttribute("aria-current", "true");
  await recent.getByRole("searchbox", { name: "搜索最近聊天" }).fill("假期");
  await expect(recent.getByRole("button", { name: /假期前的最后工作/ })).toBeVisible();
  await expect(recent.getByRole("button", { name: /M7 验证会话/ })).toHaveCount(0);
  await recent.getByRole("button", { name: /假期前的最后工作/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "假期前的最后工作" })).toBeVisible();
  await expect(page.getByText("移动端最近聊天还需要补齐。")).toBeVisible();

  await page.getByRole("button", { name: "新建对话" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "新对话" })).toBeVisible();
  await expect(page.getByText("开始一段新对话")).toBeVisible();
  await expect(page.getByText("移动端最近聊天还需要补齐。")).toHaveCount(0);
  await page.waitForTimeout(50);
  await expect(page.getByRole("heading", { level: 1, name: "新对话" })).toBeVisible();
  if (process.env.OC_CAPTURE_LAYOUT === "1") await page.screenshot({ path: "test-results/layout-mobile-new-chat.png", fullPage: true });

  const overflow = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, height: document.documentElement.scrollHeight, viewport: window.innerHeight }));
  expect(overflow.scroll).toBeLessThanOrEqual(overflow.client);
  expect(overflow.height).toBeLessThanOrEqual(overflow.viewport);
});

test("M7 Chat reconciles a tool-interleaved persisted turn without repeating its final reply", async ({ page }) => {
  let turnStarted = false;
  const initialMessages = [
    { id: 1, role: "user", content: "现在我有多少个项目" },
    { id: 2, role: "assistant", content: "目前是 4 个。" },
  ];
  const completedMessages = [
    ...initialMessages,
    { id: 3, role: "user", content: "这些项目都运行在哪些机器上" },
    { id: 4, role: "assistant", content: "我先确认部署配置。", tool_calls: [{ id: "call-a", function: { name: "mcp_oc_app_contexture_open", arguments: "{}" } }] },
    { id: 5, role: "tool", tool_call_id: "call-a", content: "部署资料" },
    { id: 6, role: "assistant", content: "结论：目前运行在核心机和北京节点。" },
  ];
  await page.unroute("**/api/assistant/sessions/session-m7");
  await page.unroute("**/api/assistant/turns");
  await page.unroute("**/api/assistant/runs/run-m7/events*");
  await page.unroute("**/api/assistant/runs/run-m7");
  await page.route("**/api/assistant/sessions/session-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, session: { session: { id: "session-m7", messages: turnStarted ? completedMessages : initialMessages } } }) }));
  await page.route("**/api/assistant/turns", async (route) => { turnStarted = true; return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "running", last_event_id: null }) }); });
  await page.route("**/api/assistant/runs/run-m7/events*", (route) => route.fulfill({ contentType: "text/event-stream", body: [
    { event: "message.delta", event_id: "run-m7:1", seq: 1, delta: "结论：目前运行在核心机和北京节点。" },
    { event: "run.completed", event_id: "run-m7:2", seq: 2, output: "结论：目前运行在核心机和北京节点。" },
  ].map((event) => `data: ${JSON.stringify(event)}\n\n`).join("") }));
  await page.route("**/api/assistant/runs/run-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "completed", last_event_id: "run-m7:2" }) }));

  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await composer.fill("这些项目都运行在哪些机器上");
  await composer.press("Enter");
  await expect(page.getByText("结论：目前运行在核心机和北京节点。", { exact: true })).toHaveCount(1);
  await expect(page.getByText("这些项目都运行在哪些机器上", { exact: true })).toHaveCount(1);
});

test("M7 Automation reads bodies on demand and returns an action receipt", async ({ page }) => {
  await page.goto("/cockpit?v=automation");
  await page.locator(".oc-m7-job-index > button").filter({ hasText: "每日复盘" }).click();
  await expect(page).toHaveURL(/job=resident-automation/);
  await page.getByText("任务意图", { exact: true }).click();
  await expect(page.getByText("复盘今日事实、判断和下一步。")).toBeVisible();
  await page.locator(".oc-m7-run-history > div > button").click();
  await expect(page.getByText("运行结论：M6 已完成，开始 M7。")).toBeVisible();
  await page.getByRole("button", { name: "立即运行" }).click();
  await expect(page.getByRole("alertdialog", { name: "确认自动化动作" })).toBeVisible();
  await page.getByRole("button", { name: "确认立即运行" }).click();
  await expect(page.getByText(/receipt resident-start/)).toBeVisible();
});

test("M6 Information catalog shows the full inbound, agent, processing and outbound chain", async ({ page }) => {
  await page.goto("/cockpit?v=onboarding&system=integrations");
  await expect(page).toHaveURL(/v=onboarding&system=integrations/);
  for (const group of ["Provider 能力", "入站连接", "应用与工具连接", "出站连接"]) await expect(page.getByText(group, { exact: true }).first()).toBeVisible();
  await expect(page.getByText("飞书群消息", { exact: true })).toBeVisible();
  await expect(page.getByText("新闻与订阅源", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /OC App · Contexture/ }).click();
  await expect(page).toHaveURL(/capability=resident-connection/);
  await expect(page.getByText("Hermes", { exact: true }).last()).toBeVisible();
  await page.reload();
  await expect(page.getByText("Hermes", { exact: true }).last()).toBeVisible();
  await page.goBack();
  await expect(page).not.toHaveURL(/capability=/);
});

test("M7 Chat keeps the composer usable at 390px", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await expect(composer).toBeVisible();
  await composer.fill("移动端问题");
  await composer.press("Enter");
  await expect(page.getByText("先验证流式链路，", { exact: true })).toBeVisible();
  await expect(page.getByText("再触发自动化。", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M7 mobile Chat creates a new Session and restores its canonical deep link", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=chat");
  await page.getByRole("button", { name: "＋ 新会话" }).click();
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await expect(composer).toBeVisible();
  await composer.fill("开启一条新会话");
  await composer.press("Enter");
  await expect(page).toHaveURL(/assistant_session=session-m7/);
  await expect(page.getByText("先验证流式链路，", { exact: true })).toBeVisible();
  await expect(page.getByText("再触发自动化。", { exact: true })).toBeVisible();
});

test("M7 interrupted SSE remains running/unknown and offers cursor reconnect", async ({ page }) => {
  await page.route("**/api/assistant/runs/run-m7/events*", (route) => route.fulfill({ contentType: "text/event-stream", body: "" }));
  await page.route("**/api/assistant/runs/run-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "running", last_event_id: null }) }));
  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await composer.fill("制造一次断流"); await composer.press("Enter");
  await expect(page.getByRole("alert").getByText("运行状态没有被伪装为完成")).toBeVisible();
  await expect(page.getByRole("button", { name: "重连事件流" })).toBeVisible();
  await expect(page.getByText("interrupted, not complete")).toBeVisible();
});

test("M7 approval, clarification and steer responses return to the owned active run", async ({ page }) => {
  let approval = ""; let clarification = ""; let steer = "";
  await page.route("**/api/assistant/runs/run-m7/events*", (route) => route.fulfill({ contentType: "text/event-stream", body: [
    { event: "approval.requested", event_id: "approval-evt", payload: { approval_id: "approval-1", summary: "允许读取一份私域材料", choices: ["once", "deny"] } },
    { event: "clarify.requested", event_id: "clarify-evt", payload: { clarification_id: "clarify-1", question: "选择分析范围", choices: ["本周", "本月"] } },
  ].map((event) => `data: ${JSON.stringify(event)}\n\n`).join("") }));
  await page.route("**/api/assistant/runs/run-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "running", last_event_id: "clarify-evt" }) }));
  await page.route("**/api/assistant/runs/run-m7/approval", async (route) => { approval = route.request().postDataJSON().choice; return route.fulfill({ contentType: "application/json", body: "{}" }); });
  await page.route("**/api/assistant/runs/run-m7/clarification", async (route) => { clarification = route.request().postDataJSON().response; return route.fulfill({ contentType: "application/json", body: "{}" }); });
  await page.route("**/api/assistant/runs/run-m7/messages", async (route) => { const body = route.request().postDataJSON(); steer = `${body.mode}:${body.message}`; return route.fulfill({ contentType: "application/json", body: "{}" }); });
  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" }); await composer.fill("需要交互"); await composer.press("Enter");
  await page.getByRole("button", { name: "仅这次" }).click();
  await page.getByRole("button", { name: "本周" }).click();
  await page.getByLabel("补充方式").selectOption("steer"); await composer.fill("调整当前方向"); await composer.press("Enter");
  await expect.poll(() => approval).toBe("once"); await expect.poll(() => clarification).toBe("本周"); await expect.poll(() => steer).toBe("steer:调整当前方向");
});

test("M7 long Session progressively reveals a bounded 200-message window", async ({ page }) => {
  const messages = Array.from({ length: 1000 }, (_, index) => ({ role: index % 2 ? "assistant" : "user", content: `历史消息 ${index + 1}` }));
  await page.route("**/api/assistant/sessions/session-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ session: { session: { id: "session-m7", messages } } }) }));
  await page.goto("/cockpit?v=chat&assistant_session=session-m7");
  await expect(page.locator(".oc-m7-transcript > article")).toHaveCount(200);
  const started = Date.now();
  await page.getByRole("button", { name: "显示更早的 200 条" }).click();
  await expect(page.locator(".oc-m7-transcript > article")).toHaveCount(400);
  // Keep the DOM window bounded and its expansion interactive even on the
  // shared verification host, where CPU load is intentionally not isolated.
  expect(Date.now() - started).toBeLessThan(5000);
});

test("M7 Automation create validates required fields and exposes its audit receipt", async ({ page }) => {
  await page.goto("/cockpit?v=automation");
  await page.getByRole("button", { name: "＋ 安排任务" }).click();
  const create = page.locator(".oc-m7-automation-form");
  await create.getByLabel("任务名称 *").fill("周复盘");
  await create.getByLabel("每周一 09:30").check();
  await create.getByLabel("希望它完成什么 *").fill("总结本周判断与证据。");
  await create.getByRole("button", { name: "创建自动化" }).click();
  await expect(page.getByText(/receipt resident-create/)).toBeVisible();
  await expect(page.locator(".oc-m7-job-index > button").filter({ hasText: "周复盘" })).toBeVisible();
});

test("M7 API authentication failure refreshes the principal instead of preserving a false session", async ({ page }) => {
  let probes = 0;
  let loginReturn = "";
  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => { probes += 1; return route.fulfill({ contentType: "application/json", body: JSON.stringify(probes === 1 ? { login_required: true, authed: true, user: "founder", principal: { kind: "founder", id: "e2e" } } : { login_required: true, authed: false, user: null, principal: null }) }); });
  await page.unroute("**/api/assistant/sessions");
  await page.route("**/api/assistant/sessions", (route) => route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ error: "authentication_required" }) }));
  await page.route("**/api/auth/start?*", (route) => {
    loginReturn = new URL(route.request().url()).searchParams.get("return_to") ?? "";
    return route.fulfill({ contentType: "text/html", body: "<h1>Identity provider</h1>" });
  });
  await page.goto("/cockpit?v=chat");
  await expect(page.getByRole("heading", { name: "Identity provider" })).toBeVisible();
  await expect.poll(() => loginReturn).toBe("/cockpit?v=chat");
  expect(probes).toBeGreaterThanOrEqual(2);
});

test("M8 Team directory keeps Role scope and capability sections in one workspace", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Team 团队概况" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: /Team Role 分区/ })).toHaveCount(0);
  await page.getByRole("treeitem", { name: /operator.*team\/operator/i }).click();
  await expect(page).toHaveURL(/team_node=role%3Ateam%252Foperator/);
  const sections = page.getByRole("navigation", { name: /operator Role 分区/ });
  await expect(sections.getByRole("link")).toHaveCount(4);
  await expect(sections.getByRole("link", { name: /Skills/ })).toBeVisible();
  await expect(sections.getByRole("link", { name: /MCP/ })).toBeVisible();
  await expect(sections.getByRole("link", { name: /Tools/ })).toBeVisible();
  await expect(page).not.toHaveURL(/obj=/);

  await sections.getByRole("link", { name: /Tools/ }).click();
  await page.getByRole("tree", { name: "Team Role 目录" }).getByRole("treeitem").first().click();
  await expect(page).toHaveURL(/\?v=map&kind=team$/);
  await expect(page.getByRole("article", { name: "Team 团队概况" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: /Role 分区/ })).toHaveCount(0);

  await page.goto("/cockpit?v=map&kind=team&team_view=tools");
  await expect(page).toHaveURL(/\?v=map&kind=team$/);
  await expect(page.getByRole("article", { name: "Team 团队概况" })).toBeVisible();
});

test("M8 Team deep-links Skill procedures and Tool contracts from their Role", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=team");
  await page.getByRole("searchbox", { name: "搜索 Role 或成员能力" }).fill("records.read");
  await page.getByRole("treeitem", { name: /architect.*team\/architect/i }).click();
  await page.getByRole("navigation", { name: /architect Role 分区/ }).getByRole("link", { name: /Tools/ }).click();
  await page.getByRole("button", { name: /records\.read/ }).click();
  await expect(page).toHaveURL(/team_view=tools&team_item=tool%3Arecords\.read/);
  await expect(page.getByRole("heading", { level: 3, name: "records.read" })).toBeVisible();
  await expect(page.locator(".oc-m8-capability-detail > p").filter({ hasText: "读取回执。" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "调用参数" })).toBeVisible();
  await expect(page.getByText("receipt_id", { exact: true })).toBeVisible();
  await expect(page.getByText("要读取的回执 id。", { exact: true })).toBeVisible();

  await page.getByRole("navigation", { name: /architect Role 分区/ }).getByRole("link", { name: /MCP/ }).click();
  await page.getByRole("button", { name: /brain-mcp/ }).click();
  await expect(page).toHaveURL(/team_view=mcp&team_item=team-resource%3Abrain-mcp/);
  await expect(page.getByRole("heading", { level: 3, name: "brain-mcp" })).toBeVisible();
  await expect(page.getByText("这是 Role 使用的 MCP server/connection")).toBeVisible();

  await page.goto("/cockpit?v=map&kind=team&obj=skill%3Asource-grounding");
  await expect(page).toHaveURL(/team_view=skills&team_item=skill%3Asource-grounding/);
  await expect(page.getByRole("heading", { level: 3, name: "source-grounding" })).toBeVisible();
  await expect(page.locator(".oc-m8-capability-detail > p").filter({ hasText: "绑定来源。" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "完整执行流程" })).toBeVisible();
  await expect(page.getByText("找到一手来源。", { exact: true })).toBeVisible();
  await expect(page.getByText("把结论绑定到证据。", { exact: true })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /architect.*team\/architect/i })).toHaveAttribute("aria-selected", "true");
});

test("M8 Architecture opens Role, Skill and Tool nodes with routing descriptions", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=architecture&role_surface=runtime&role_ref=team%2Farchitect");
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

test("M8 Team Build records reviewed evidence and starts only a bounded dry-run", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=team&lens=build");
  await page.getByText("已有能力优化 · SkillOpt", { exact: true }).click();
  await page.getByLabel("目标 Skill").selectOption("source-grounding");
  await page.getByLabel("已审核 Taskset").selectOption("taskset-m8");
  await page.getByLabel("任务集 JSON").setInputFiles({ name: "source-grounding.json", mimeType: "application/json", buffer: Buffer.from('[{"prompt":"验证 fail-closed"}]') });
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: /保存任务集/ }).click();
  await expect(page.getByText(/taskset recorded · m8-taskset-new/)).toBeVisible();
  await page.getByRole("button", { name: "先预演" }).click();
  await expect(page.getByText(/evolution rehearsal · m8-run-new/)).toBeVisible();
});

test("M8 Team Review confirms one governance write and exposes its receipt", async ({ page }) => {
  let writes = 0;
  await page.route("**/api/team/drafts/draft-m8/decision", async (route) => { writes += 1; await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, decision: "approved", audit: { receipt_id: "review-once" } }) }); });
  await page.goto("/cockpit?v=map&kind=team&lens=review");
  await page.getByRole("button", { name: "批准晋级" }).click();
  await expect(page.getByRole("alertdialog", { name: "确认团队治理动作" })).toBeVisible();
  await page.getByRole("button", { name: "确认写入" }).click();
  await expect(page.getByText(/review-once/)).toBeVisible();
  expect(writes).toBe(1);
});

test("M8 Team Review sends an accepted provider candidate to Draft review without claiming approval", async ({ page }) => {
  const withCandidate = structuredClone(m5SpacePageFixture);
  const run = withCandidate.team.portal.ops.runs[0]!;
  run.accepted = true;
  Reflect.set(run, "draft_id", null);
  await page.unroute("**/api/space");
  await page.route("**/api/space", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(withCandidate) }));
  await page.goto("/cockpit?v=map&kind=team&lens=review");
  await page.getByRole("button", { name: "送入审核" }).click();
  const dialog = page.getByRole("alertdialog", { name: "确认团队治理动作" });
  await expect(dialog).toContainText("只会把候选转换成待审 Team Draft");
  await expect(dialog).not.toContainText("批准候选");
});

test("M8 Team Run keeps provider ceilings, routine state and run receipts together", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=team&lens=run");
  await page.getByText("固定已审证据优化 · SkillOpt", { exact: true }).click();
  await expect(page.getByText(/proposal-only/).first()).toBeVisible();
  await page.getByRole("button", { name: "立即运行" }).click();
  await page.getByRole("button", { name: "确认执行" }).click();
  await expect(page.getByText(/立即运行 · 每日能力检查 · m8-routine-new/)).toBeVisible();
});

test("M8 Team learning connects scheduled Session evidence, recommendation triage and capability construction", async ({ page }) => {
  const learning = {
    tasks: [{ task_id: "learn_aaaaaaaaaaaaaaaaaaaa", title: "每周研究返工学习", objective: "识别重复的资料核验步骤", source: "resident-assistant", authorization: "Founder authorized owned sessions", status: "active", cadence: { kind: "weekly", hour: 3, minute: 0, weekday: 1 }, timezone: "Asia/Shanghai", provider_job_id: "abc123def456", provider_next_run_at: "2026-09-07T03:00:00Z", created_at: "2026-09-05T00:00:00Z", updated_at: "2026-09-05T00:00:00Z", created_by: "founder" }],
    recommendations: [{ recommendation_id: "rec_aaaaaaaaaaaaaaaaaaaa", task_id: "learn_aaaaaaaaaaaaaaaaaaaa", title: "补充资料来源核验 Skill", rationale: "三个 Session 重复执行同样的发布方与仓库交叉核验。", target_ref: "role:researcher", status: "pending", evidence_refs: ["oc_cockpit_alpha"], batch_ids: ["batch_alpha"], created_at: "2026-09-05T00:00:00Z", updated_at: "2026-09-05T00:00:00Z" }],
    sources: [{ id: "resident-assistant", label: "聊天 Tab 历史 Session", status: "ready" }],
    scheduler: { name: "hermes-team-ops", status: "configured", resident: false },
  };
  await page.route("**/api/team/ops/learning**", async (route) => {
    if (route.request().method() === "GET") await route.fulfill({ contentType: "application/json", body: JSON.stringify(learning) });
    else await route.fulfill({ contentType: "application/json", body: JSON.stringify({ recommendation: { ...learning.recommendations[0], status: "building", construction_id: "ta_aaaaaaaaaaaaaaaaaaaaaaaa" } }) });
  });
  await page.route("**/api/team/ops/acquisition?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ task: {
    task_id: "ta_aaaaaaaaaaaaaaaaaaaaaaaa", title: "补充资料来源核验 Skill", brief: "比较并适配现有资料核验能力", goal: "improve", target_role: "researcher", status: "active", stage: "inspect", pending_action: "检查当前 Team 能力", updated_at: "2026-09-05T00:00:00Z", candidate_count: 0, candidates: [], draft_ids: [], searches: [], events: [],
  } }) }));
  await page.goto("/cockpit?v=map&kind=team&lens=run");
  await expect(page.getByRole("heading", { name: "历史 Session 学习" })).toBeVisible();
  await expect(page.getByText("独立 Team Hermes · 定时已就绪")).toBeVisible();
  await expect(page.getByText("每周研究返工学习")).toBeVisible();
  await page.getByRole("link", { name: "治理", exact: true }).click();
  await expect(page).toHaveURL(/team_area=governance/);
  await expect(page.getByText("补充资料来源核验 Skill")).toBeVisible();
  await page.getByRole("button", { name: "进入能力建设" }).click();
  await page.getByLabel("判断理由").fill("重复模式清晰，值得进入建设比较现有能力。");
  await page.getByRole("button", { name: "确认进入能力建设" }).click();
  await expect(page).toHaveURL(/team_area=build&team_task=ta_aaaaaaaaaaaaaaaaaaaaaaaa/);
});

test("M8 Team capability construction starts from one goal and restores its Team Hermes run", async ({ page }) => {
  let runPolled = false;
  const task = {
    task_id: "ta_bbbbbbbbbbbbbbbbbbbbbbbb", title: "帮 Researcher 补上资料核验能力",
    brief: "帮 Researcher 补上资料核验能力，优先使用已有工具。", goal: "introduce",
    target_role: "architect", status: "active", stage: "inspect",
    pending_action: "选择或查找方案", updated_at: "2026-09-05T00:00:00Z",
    revision: 2, controller_generation: 1, candidate_count: 0, candidates: [], changes: [],
    validations: [], draft_ids: [], drafts: [], delivery_receipts: [], searches: [], events: [],
    steps: [{ id: "inspect", applicable: true, status: "current" }, { id: "prepare", applicable: true, status: "pending" }, { id: "validate", applicable: true, status: "pending" }, { id: "review", applicable: true, status: "pending" }, { id: "effective", applicable: true, status: "pending" }],
    assistant: { active_run_id: "run_99999999999999999999999999999999", status: "running", error: "" },
  };
  await page.route("**/api/team/ops/acquisitions/start", async (route) => {
    const body = route.request().postDataJSON();
    expect(body).toMatchObject({ brief: task.brief, target_role: "architect" });
    expect(body.request_key).toBeTruthy();
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ task, created: true, assistant: { run_id: task.assistant.active_run_id, status: "running" } }) });
  });
  await page.route("**/api/team/ops/acquisition?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ task: runPolled ? { ...task, pending_action: "已保存首个检查结果" } : task }) }));
  await page.route("**/api/team/ops/assistant/status", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ assistant: { status: "configured", detail: "独立 Team Hermes 协作环境", engine: "hermes", instance_id: "team", lifecycle: "persistent", resident: false, mode: "capability-collaboration", tool_plane: { "oc-app": { status: "ready", tool_count: 3 } }, execution_budget: { day: "2026-09-05", active: 1, max_active: 2, interactive_reserve: 1, starts: { interactive: 1, background: 0 }, daily_start_limit: 16, confirmed_tokens: 1200, daily_confirmed_token_limit: 250000 } } }) }));
  await page.route("**/api/team/ops/assistant/session?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ session: { id: "oc_team_" + task.task_id, messages: [{ role: "system", content: "INTERNAL_TEAM_SYSTEM_PROMPT" }, { role: "user", content: task.brief }, { role: "tool", content: "INTERNAL_TEAM_TOOL_RESULT" }, { role: "assistant", content: "" }, { role: "assistant", content: "我会先检查现有声明和历史采纳记录。" }] } }) }));
  await page.route("**/api/team/ops/assistant/run?**", (route) => { runPolled = true; return route.fulfill({ contentType: "application/json", body: JSON.stringify({ run: { run_id: task.assistant.active_run_id, status: "running" } }) }); });

  await page.goto("/cockpit?v=map&kind=team&lens=build");
  await expect(page.getByRole("heading", { name: "告诉团队，你希望它接下来会什么" })).toBeVisible();
  await expect(page.getByLabel("标题")).toHaveCount(0);
  await expect(page.getByLabel("建设类型")).toHaveCount(0);
  await page.getByLabel("建设目标").fill(task.brief);
  await page.getByLabel("影响对象").selectOption("architect");
  await page.getByRole("button", { name: "开始准备 →" }).click();
  await expect(page).toHaveURL(/team_task=ta_bbbbbbbbbbbbbbbbbbbbbbbb/);
  await expect(page.getByRole("heading", { name: "团队助手" })).toBeVisible();
  await expect(page.getByText("我会先检查现有声明和历史采纳记录。")).toBeVisible();
  await expect(page.getByText("INTERNAL_TEAM_SYSTEM_PROMPT")).toHaveCount(0);
  await expect(page.getByText("INTERNAL_TEAM_TOOL_RESULT")).toHaveCount(0);
  await expect(page.getByText("已保存首个检查结果")).toBeVisible();
  await expect(page.getByRole("list", { name: "能力建设进度" })).toContainText("准备方案");
  await expect(page.getByText("无需先选择 Provider 或填写接入参数")).toBeVisible();
});

test("M8 Team catalogues a public Skill pack and pins one selected component", async ({ page }) => {
  const components = ["api-design", "debugging", "frontend", "git", "performance", "research", "security", "tdd", "testing", "typescript"].map((name, index) => ({
    component_id: `skill_${index}`, name, kind: "skill", root: `skills/${name}`,
    maturity: "published", status: "ready",
  }));
  const candidate = {
    candidate_id: "cand_mattpocock", name: "mattpocock/skills", description: "Skills For Real Engineers",
    source: "url", locator: "https://github.com/mattpocock/skills", url: "https://github.com/mattpocock/skills",
    kind: "plugin", status: "catalogued", revision: "3cca18b368ae95cdbdebbff572ccafa662551015",
    digest: "a".repeat(64), materialization: "component-catalog", files: [], components,
  };
  const task = {
    task_id: "ta_cccccccccccccccccccccccc", title: "引入 mattpocock/skills", brief: "看看这个 Skill 包怎么引入团队",
    goal: "introduce", target_role: "", status: "waiting_input", stage: "discover",
    pending_action: "选择要固定的 Skill", updated_at: "2026-09-05T00:00:00Z", revision: 4,
    controller_generation: 1, candidate_count: 1, candidates: [candidate], changes: [], validations: [],
    draft_ids: [], drafts: [], delivery_receipts: [], searches: [], events: [], assistant: { status: "completed" },
    steps: [{ id: "inspect", applicable: true, status: "done" }, { id: "prepare", applicable: true, status: "current" }, { id: "validate", applicable: true, status: "pending" }, { id: "review", applicable: true, status: "pending" }, { id: "effective", applicable: true, status: "pending" }],
  };
  let selected = "";
  await page.route("**/api/team/ops/acquisition?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ task }) }));
  await page.route("**/api/team/ops/acquisition/stage", async (route) => {
    selected = route.request().postDataJSON().component_id;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ task: { ...task, candidates: [{ ...candidate, status: "staged", kind: "skill", selected_component: components[7], components: [], files: [{ path: "SKILL.md", bytes: 120, preview: "Test first" }] }] } }) });
  });
  await page.route("**/api/team/ops/assistant/status", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ assistant: { status: "configured", detail: "独立 Team Hermes 协作环境", engine: "hermes", instance_id: "team", resource_kind: "team", lifecycle: "persistent", api_only: true, resident: false, mode: "capability-collaboration" } }) }));
  await page.route("**/api/team/ops/assistant/session?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ session: null }) }));

  await page.goto("/cockpit?v=map&kind=team&lens=build&team_task=ta_cccccccccccccccccccccccc");
  await expect(page.getByText("包含 10 个 Skill")).toBeVisible();
  await page.getByRole("textbox", { name: "查找包内 Skill" }).fill("tdd");
  await expect(page.getByText("tdd", { exact: true })).toBeVisible();
  await expect(page.getByText("frontend", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "选择并固定" }).click();
  await expect.poll(() => selected).toBe("skill_7");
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
  await page.goto("/cockpit?v=map&kind=architecture&role_ref=system%2Faccount");
  await expect(page.getByRole("heading", { name: "Account Authority" })).toBeVisible();
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("session-epoch");
  await expect(page.getByRole("treeitem", { name: /System.*system/ })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /Account Authority.*system\/account/ })).toBeVisible();
  await page.getByRole("link", { name: /运行命令面/ }).click();
  await expect(page).toHaveURL(/role_surface=runtime/);
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("receipt_id");
  await expect(page.getByRole("treeitem", { name: /Team.*team/ })).toBeVisible();
  await page.getByRole("treeitem", { name: /architect.*team\/architect/i }).click();
  await expect(page.getByRole("button", { name: /records\.read.*读取回执/ })).toBeVisible();
});

test("M8 keeps graph engines out of the ordinary Team directory", async ({ page }) => {
  // Two document navigations are required to prove the initial shell and the
  // Team directory both remain free of graph-engine resources.
  test.setTimeout(60_000);
  await page.goto("/");
  expect(await page.evaluate(() => performance.getEntriesByType("resource").some((entry) => entry.name.includes("cytoscape")))).toBe(false);
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
  expect(await page.evaluate(() => performance.getEntriesByType("resource").some((entry) => entry.name.includes("cytoscape")))).toBe(false);
});

test("M8 Team directory keeps a 500-Role fixture operable while capabilities remain Role members", async ({ page }) => {
  const roleNodes: Record<string, unknown>[] = [];
  const rootMembers: Record<string, unknown>[] = [];
  for (let index = 0; index < 520; index += 1) {
    const ref = `team/role-${index}`;
    const skillRef = `${ref}/skill-${index}`;
    rootMembers.push({ ref, kind: "role", slot: "child" });
    roleNodes.push({ ref, name: `Role ${index}`, kind: "role", description: `Capability owner ${index}`, presentation: null, plane: "model", parent_ref: "team", ordinal: index, members: [{ ref: skillRef, kind: "skill", slot: "skill" }], uses: [], dependents: [], role: { authored_instructions: "bounded", effective_instructions: "bounded", pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: {} });
    roleNodes.push({ ref: skillRef, name: `Skill ${index}`, kind: "skill", description: "stress capability", presentation: null, plane: "model", parent_ref: ref, ordinal: 0, members: [], uses: [], dependents: [], role: null, skill: { authored_instructions: "", effective_instructions: "" }, tool: null, extensions: {} });
  }
  const stressed = structuredClone(m8TeamTreeFixture) as unknown as { surfaces: Array<{ catalog: { nodes: Record<string, unknown>[]; counts: { role: number; skill: number; tool: number } } }> };
  const root = stressed.surfaces[0]!.catalog.nodes.find((node) => node.ref === "team")!;
  root.members = rootMembers;
  stressed.surfaces[0]!.catalog.nodes = [root, ...roleNodes];
  stressed.surfaces[0]!.catalog.counts = { role: 521, skill: 520, tool: 0 };
  await page.route("**/api/team/tree", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(stressed) }));
  await page.goto("/cockpit?v=map&kind=team");
  const started = Date.now();
  await expect(page.getByRole("toolbar", { name: "Hierarchy browser 工具栏" }))
    .toContainText("520 / 520 Roles", { timeout: 10_000 });
  await expect(page.getByRole("tree", { name: "Team Role 目录" }).getByRole("treeitem")).toHaveCount(521);
  expect(Date.now() - started).toBeLessThan(12000);
});

test("M8 Architecture searches a 1100-Role tree while preserving its root ancestor", async ({ page }) => {
  const roles = Array.from({ length: 1100 }, (_, index) => ({ ref: `system/role-${index}`, name: `Role ${index}`, kind: "role", description: `Declared role ${index}`, presentation: null, plane: "model", parent_ref: "system", ordinal: index, members: [], uses: [], dependents: [], role: { authored_instructions: "read boundary", effective_instructions: "read boundary", pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: {} }));
  const stressed = structuredClone(m8RoleMapFixture) as unknown as { surfaces: Array<{ catalog: { nodes: Record<string, unknown>[]; counts: { role: number; skill: number; tool: number } } }> };
  const root = stressed.surfaces[1]!.catalog.nodes.find((node) => node.ref === "system")!;
  root.members = roles.map((role) => ({ ref: role.ref, kind: "role", slot: "child" }));
  stressed.surfaces[1]!.catalog.nodes = [root, ...roles];
  stressed.surfaces[1]!.catalog.counts = { role: 1101, skill: 0, tool: 0 };
  await page.route("**/api/system/role-map", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(stressed) }));
  await page.goto("/cockpit?v=map&kind=architecture");
  const started = Date.now();
  await page.getByRole("searchbox", { name: "搜索 Role、Skill 或 Tool" }).fill("Role 1099");
  await expect(page.getByRole("treeitem", { name: /System.*system/ })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /Role 1099.*system\/role-1099/ })).toBeVisible();
  expect(Date.now() - started).toBeLessThan(12000);
});

test("M9 Runtime Center locates a typed resource and confirms exactly one Authority write", async ({ page }) => {
  let writes = 0;
  await page.route("**/api/runtime/runners/runner-main", async (route) => { writes += 1; await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, audit: { receipt_id: "runner-drain-once" } }) }); });
  await page.goto("/cockpit?v=workbench&runtime_resource=runner-main");
  await expect(page.getByRole("heading", { name: "Primary Runner" })).toBeVisible();
  await expect(page.getByText("machine://core → claude-code → claude-code → agent://founder").last()).toBeVisible();
  await page.getByRole("button", { name: "排空" }).click();
  await expect(page.getByRole("alertdialog", { name: "确认运行操作" })).toBeVisible();
  await page.getByRole("button", { name: "确认执行" }).click();
  await expect(page.getByText("操作完成 · runner-drain-once")).toBeVisible();
  expect(writes).toBe(1);
});

test("M9 Runtime Center exposes a confirmed Runner without waiting for a federated reread", async ({ page }) => {
  let centerReads = 0;
  await page.unroute("**/api/runtime-center?*");
  await page.route("**/api/runtime-center?*", (route) => {
    centerReads += 1;
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(m9RuntimeCenterFixture) });
  });
  await page.unroute("**/api/runtime/runners");
  await page.route("**/api/runtime/runners", (route) => route.fulfill({ status: 201, json: {
    created: true,
    runner: {
      runner_ref: "runner-confirmed", name: "Confirmed Runner", machine_ref: "machine://core", profile: null,
      hand: "claude-code", agent_ref: "agent://founder", status: "disabled",
      max_concurrency: 1, revision: 1,
    },
  } }));

  await page.goto("/cockpit?v=workbench&runtime_view=resources");
  await expect(page.getByRole("heading", { name: "运行配置" })).toBeVisible();
  const readsBeforeCreate = centerReads;
  const create = page.locator("details").filter({ hasText: "新建自动执行位" });
  await create.getByText("＋ 新建自动执行位（高级）").click();
  await create.getByLabel("执行位 ID").fill("runner-confirmed");
  await create.getByLabel("显示名称").fill("Confirmed Runner");
  await create.getByLabel("机器引用").fill("machine://core");
  await create.getByLabel("Agent 引用").fill("agent://founder");
  await create.getByLabel("兼容执行模板（高级）").fill("claude-code");
  await create.getByRole("button", { name: "预览写入" }).click();
  await page.getByRole("button", { name: "确认执行" }).click();

  const runnerRow = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "自动执行位", exact: true }) });
  await expect(runnerRow.getByRole("button", { name: /Confirmed Runner.*runner-confirmed/ })).toBeVisible();
  expect(centerReads).toBe(readsBeforeCreate);
});

test("M9 Project runtime keeps its fixed workspace read-only and confirms automation", async ({ page }) => {
  await page.goto("/cockpit?v=workbench&runtime_view=schedules");
  await page.getByRole("button", { name: /algorithm_practice.*project:algorithm_practice/i }).click();
  const actions = page.locator("section.oc-m9-resource-actions").filter({ hasText: "项目自动执行" });
  await expect(actions).toContainText("固定目录：");
  await expect(actions.getByLabel("工作目录")).toHaveCount(0);
  await page.getByRole("button", { name: "停用自动化" }).click();
  await expect(page.getByText("停用 algorithm_practice 自动化")).toBeVisible();
  await page.getByRole("button", { name: "确认执行" }).click();
  await expect(page.getByText("操作完成 · m9-automation-write")).toBeVisible();
});

test("M9 Runtime Center keeps a 1000-resource fixture bounded and searchable", async ({ page }) => {
  const stressed = structuredClone(m9RuntimeCenterFixture);
  stressed.resources.agents = Array.from({ length: 1000 }, (_, index) => ({ ref: `agent://stress-${index}`, name: `Stress Agent ${index}`, harness: "codex", registered: true as const, routable: true, active: index === 999 }));
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(stressed) }));
  await page.goto("/cockpit?v=workbench&runtime_view=resources");
  await expect(page.locator(".oc-m9-table-scroll tbody tr")).toHaveCount(250);
  await page.getByRole("searchbox", { name: "搜索运行配置" }).fill("Stress Agent 999");
  await expect(page.getByRole("button", { name: /Stress Agent 999.*agent:\/\/stress-999/i })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M9 Execution exposes only the Cockpit/provider boundary and preserves Task return", async ({ page }) => {
  await page.goto("/cockpit?v=workbench&workbench=execution&session=session-m9&project=algorithm_practice&task=305&origin=manual_created&entry=project.task");
  const frame = page.getByTitle("OC Agent 执行现场");
  await expect(frame).toHaveAttribute("src", "https://runtime.example.test/__oc/workbench/c/session-m9");
  await expect(frame).toHaveAttribute("allow", /clipboard-read; clipboard-write/);
  await expect(frame).toHaveAttribute("sandbox", /allow-downloads/);
  await expect(page.getByRole("link", { name: "在新窗口打开 ↗" })).toHaveAttribute("target", "_blank");
  await expect(page.frameLocator('iframe[title="OC Agent 执行现场"]').getByRole("heading", { name: "Omnigent Provider Fixture" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "执行现场操作" }).getByText(/Terminal|Files|Transcript|Diff/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "进入 Agent 工作区" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "返回 OC 工具栏" })).toHaveCount(0);
  await page.getByRole("link", { name: "返回 Task #305" }).click();
  await expect(page).toHaveURL(/v=map.*obj=project%3Aalgorithm_practice.*task=305/);
});

test("M9 HITL execution returns to Today while retaining its related Task", async ({ page }) => {
  await page.goto("/cockpit?v=workbench&workbench=execution&session=session-m9&project=algorithm_practice&task=305&origin=automation&entry=today");
  await expect(page).toHaveURL(/entry=today/);
  await expect(page.getByRole("link", { name: "返回待我处理" })).toHaveAttribute("href", "/cockpit");
  await expect(page.getByRole("link", { name: "查看关联 Task #305 →" })).toBeVisible();
  await page.getByRole("link", { name: "返回待我处理" }).click();
  await expect(page).toHaveURL(/\/cockpit$/);
  await expect(page.getByRole("heading", { level: 1, name: "待我处理" })).toBeVisible();
});

test("M9 completes Project Task to Provider and Back without losing context", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305");
  await page.getByRole("button", { name: "进入执行 DAG · 3 个 Task →" }).click();
  await page.getByRole("button", { name: "打开 Session 现场" }).click();
  await expect(page).toHaveURL(/v=workbench.*session=session-m9.*project=algorithm_practice.*task=305/);
  await expect(page).toHaveURL(/entry=project.task/);
  await expect(page.frameLocator('iframe[title="OC Agent 执行现场"]').getByRole("heading", { name: "Omnigent Provider Fixture" })).toBeVisible();
  await page.getByRole("link", { name: "返回 Task #305" }).click();
  await expect(page.getByRole("heading", { name: "DP 状态定义复盘" })).toBeVisible();
  await expect(page.getByText("ATTEMPT / SESSION")).toHaveCount(0);
  await page.getByRole("button", { name: "进入执行 DAG · 3 个 Task →" }).click();
  await expect(page.getByText("1700 tokens")).toBeVisible();
});

test("M9 Runtime Center keeps Session return provenance separate from its related Task", async ({ page }) => {
  const pageData = structuredClone(m9RuntimeCenterFixture);
  pageData.sessions.push({ ...pageData.sessions[0]!, ref: "session-idle", title: "可继续现场", status: "idle", category: "resumable", binding: { ...pageData.sessions[0]!.binding!, task_id: "306" } });
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(pageData) }));
  await page.goto("/cockpit?v=workbench");
  await expect(page.getByRole("heading", { name: "正在协作" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "可以继续" })).toBeVisible();
  await expect(page.getByRole("link", { name: "查看 Task #305 →" })).toHaveAttribute("href", /task=305/);
  if (process.env.OC_CAPTURE_LAYOUT === "1") {
    await page.screenshot({ path: "test-results/layout-runtime-session-relations.png", fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: "test-results/layout-runtime-session-relations-mobile.png", fullPage: true });
    await page.setViewportSize({ width: 1280, height: 720 });
  }
  const enter = page.locator(".oc-m9-live article").filter({ hasText: "DP 状态定义现场" }).getByRole("button", { name: "进入现场" });
  await enter.click();
  await expect(page).toHaveURL(/entry=runtime.live/);
  await expect(page.getByRole("link", { name: "返回全部现场" })).toHaveAttribute("href", "/cockpit?v=workbench");
  await expect(page.getByRole("link", { name: "查看关联 Task #305 →" })).toBeVisible();
  const providerFrameBox = await page.locator('iframe[title="OC Agent 执行现场"]').boundingBox();
  expect(providerFrameBox?.height).toBeGreaterThan(590);
  expect(providerFrameBox?.y).toBeGreaterThanOrEqual(96);
  await expect(page.frameLocator('iframe[title="OC Agent 执行现场"]').getByRole("heading", { name: "Omnigent Provider Fixture" })).toBeVisible();
  if (process.env.OC_CAPTURE_LAYOUT === "1") await page.screenshot({ path: "test-results/layout-runtime-session-return.png", fullPage: true });
  await page.getByRole("link", { name: "返回全部现场" }).click();
  await expect(page).toHaveURL(/\?v=workbench$/);
  await expect(enter).toBeFocused();
  await page.getByRole("link", { name: "查看 Task #305 →" }).click();
  await expect(page).toHaveURL(/v=map.*obj=project%3Aalgorithm_practice.*task=305/);
  await expect(page.getByRole("heading", { name: "DP 状态定义复盘" })).toBeVisible();
});

test("M9 Automation keeps Session and Task destinations during assignment, execution and history", async ({ page }) => {
  const source = structuredClone(m9RuntimeCenterFixture.sessions[0]!);
  const pageData = {
    ...structuredClone(m9RuntimeCenterFixture),
    attempts: [{
      attempt_id: "pat_assigning", project: "algorithm_practice", task_id: "401", prefect_flow_run_ref: "prefect:assigning",
      task_session_binding_id: null, runner_ref: "runner-main", resolved_machine_ref: "machine://singapore-2",
      resolved_agent_ref: "agent://founder", resolved_agent_harness: "claude-code", control_mode: "automation_control",
      control_revision: 1, outcome: "active", outcome_reason: null, completed_at: null,
      created_at: "2026-09-04T13:58:00+08:00", updated_at: "2026-09-04T14:00:00+08:00",
    }],
    sessions: [
      { ...source, ref: "session-auto-running", title: "自动化运行现场", context: { ...source.context, origin: "automation" }, binding: { ...source.binding!, binding_id: "tsb_auto_running", origin: "automation" } },
      { ...source, ref: "session-auto-completed", title: "自动化历史现场", status: "completed", category: "completed", context: { ...source.context, origin: "automation" }, binding: { ...source.binding!, binding_id: "tsb_auto_completed", origin: "automation" }, attempt: { ...source.attempt!, outcome: "succeeded" } },
    ],
  };
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(pageData) }));
  await page.goto("/cockpit?v=workbench&runtime_view=schedules");

  const assigning = page.locator(".oc-m9-live article").filter({ hasText: "Task #401" });
  await expect(assigning.getByRole("button", { name: "现场建立中" })).toBeDisabled();
  await expect(assigning.getByRole("link", { name: "查看 Task #401 →" })).toHaveAttribute("href", /task=401/);

  const running = page.locator(".oc-m9-live article").filter({ hasText: "自动化运行现场" });
  const completed = page.locator(".oc-m9-live article").filter({ hasText: "自动化历史现场" });
  await expect(running.getByRole("button", { name: "进入现场" })).toBeVisible();
  await expect(running.getByRole("link", { name: "查看 Task #305 →" })).toBeVisible();
  await expect(completed.getByRole("button", { name: "进入现场" })).toBeVisible();
  await expect(completed.getByRole("link", { name: "查看 Task #305 →" })).toBeVisible();

  await running.getByRole("button", { name: "进入现场" }).click();
  await expect(page).toHaveURL(/entry=runtime.automation/);
  await expect(page.getByRole("link", { name: "返回自动化现场" })).toHaveAttribute("href", "/cockpit?v=workbench&runtime_view=schedules");
  await expect(page.getByRole("link", { name: "查看关联 Task #305 →" })).toBeVisible();
  await page.getByRole("link", { name: "返回自动化现场" }).click();
  await expect(page).toHaveURL(/runtime_view=schedules/);
  await expect(running.getByRole("button", { name: "进入现场" })).toBeFocused();
});

test("M9 service inventory failure does not block the personal Provider boundary", async ({ page }) => {
  const unavailable = structuredClone(m9RuntimeCenterFixture); unavailable.sources.omnigent = { availability: "unavailable", observed_at: unavailable.observed_at, error: { code: "provider_down", message: "Omnigent health probe failed" } };
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(unavailable) }));
  await page.goto("/cockpit?v=workbench&workbench=execution&session=session-m9");
  await expect(page.getByTitle("OC Agent 执行现场")).toHaveAttribute("src", "https://runtime.example.test/__oc/workbench/c/session-m9");
  await expect(page.frameLocator('iframe[title="OC Agent 执行现场"]').getByRole("heading", { name: "Omnigent Provider Fixture" })).toBeVisible();
});

test("M9 Workbench chunk is lazy and runtime selection survives refresh and Back", async ({ page }) => {
  // This contract deliberately performs four document/history navigations.
  // Keep each assertion at the shared strict timeout, but give the complete
  // multi-navigation journey enough wall-clock budget on a loaded test host.
  test.setTimeout(120_000);
  await page.goto("/");
  expect(await page.evaluate(() => performance.getEntriesByType("resource").some((entry) => entry.name.includes("workbench")))).toBe(false);
  await page.goto("/cockpit?v=workbench&runtime_resource=agent%3A%2F%2Ffounder");
  await expect(page.getByRole("heading", { name: "Founder Agent" })).toBeVisible();
  await page.reload(); await expect(page.getByRole("heading", { name: "Founder Agent" })).toBeVisible();
  await page.getByRole("button", { name: /Core Host.*host:\/\/core/i }).click();
  await expect(page).toHaveURL(/runtime_resource=host%3A%2F%2Fcore/);
  await page.goBack(); await expect(page).toHaveURL(/runtime_resource=agent%3A%2F%2Ffounder/);
});

test("M9 closes the final pending product Surface without a Legacy UI handoff", async ({ page }) => {
  await page.goto("/cockpit?v=workbench&workbench=execution&session=s-1&project=algorithm_practice&task=305#detail");
  await expect(page.getByRole("region", { name: "OC Agent 执行现场" })).toBeVisible();
  await expect(page.getByRole("link", { name: "返回运行中心" })).toHaveAttribute("href", "/cockpit?v=workbench");
  await expect(page.getByRole("link", { name: "查看关联 Task #305 →" })).toBeVisible();
  await expect(page.getByRole("link", { name: "在现有 Cockpit 中继续" })).toHaveCount(0);
});

test("M5 completes the Project materials and execution reading journey", async ({ page }) => {
  test.slow();
  await page.goto("/cockpit?v=map&kind=projects");
  await page.locator('button[data-restoration-key="project:learning"]').locator("..").locator(".oc-accessible-tree__toggle").click();
  await page.getByRole("treeitem", { name: /algorithm_practice/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByText("建立可复盘的算法训练闭环。").first()).toBeVisible();

  await page.getByRole("navigation", { name: "概况视图" }).getByRole("link", { name: "意图" }).click();
  await page.getByRole("button", { name: /瓶颈主要发生在状态定义/ }).click();
  await expect(page.getByText("记录状态选择、转移推导、实现和调试四段耗时。")).toBeVisible();

  await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容" }).click();
  await expect(page.getByRole("navigation", { name: "内容视图" }).getByRole("link")).toHaveText(["项目资料", "长期文档", "沉淀审核"]);
  await page.getByRole("button", { name: /resources/ }).click();
  await page.getByRole("button", { name: /^文件 memory\.md/ }).click();
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();

  await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "工作" }).click();
  await page.getByRole("button", { name: /DP 状态定义复盘/ }).click();
  await expect(page.getByText("ATTEMPT / SESSION")).toHaveCount(0);
  await page.getByRole("button", { name: "进入执行 DAG · 3 个 Task →" }).click();
  const executionStats = page.locator(".oc-m5-execution-stats");
  await expect(executionStats).toContainText("1Attempts");
  await expect(executionStats).toContainText("1Sessions");
  await expect(page.getByRole("button", { name: "人工接管" })).toBeVisible();
});

test("M5 intent index keeps a 1000-node authority graph responsive", async ({ page }) => {
  const large = structuredClone(m5SpacePageFixture);
  const project = large.projects[0]!.projects.find((item) => item.slug === "algorithm_practice")!;
  project.project_intent.nodes = Array.from({ length: 1000 }, (_, index) => ({
    ref: `project-intent://algorithm_practice/assumption-${index + 1}`,
    kind: "assumption" as const, state: "proposed" as const, title: `验证前提 ${index + 1}`, truth: "unknown" as const,
  }));
  project.project_intent.edges = [];
  project.project_intent.root_intents = [project.project_intent.nodes[0]!.ref];
  await page.route("**/api/space/project/algorithm_practice*", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify({ ...large, messages: [] }),
  }));
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=intent");
  const started = Date.now();
  await expect(page.locator(".oc-m5-intent-graph > button")).toHaveCount(200);
  await expect(page.getByText("已载入 200 / 1000 节点")).toBeVisible();
  expect(Date.now() - started).toBeLessThan(12000);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M4 mobile shell opens a focused business navigator", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=map&kind=projects");
  await expect(page.getByRole("heading", { level: 1, name: "项目就是目录" })).toBeVisible();
  await page.getByRole("button", { name: "展开业务导航" }).click();
  const dialog = page.getByRole("dialog", { name: "业务导航" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("link", { name: /团队/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=team$/);
  await expect(dialog).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M10 mobile More reaches Notebook and System with modal focus return", async ({ page }) => {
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
  await expect(page).toHaveURL(/\?v=onboarding$/);
  await expect(page.getByRole("heading", { name: "机器与 Agent" })).toBeVisible();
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
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByText("当前离线；读取与写入不会被显示为成功。")).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByText("当前离线；读取与写入不会被显示为成功。")).toBeHidden();
  await page.goto("/offline.html");
  await expect(page.getByRole("heading", { name: "暂时无法连接 Workspace" })).toBeVisible();
  await expect(page.getByText("没有缓存业务数据")).toBeVisible();
});

test("M4 admission gate distinguishes logged-out from connection failure", async ({ page }) => {
  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ login_required: true, authed: false, user: null, principal: null }),
  }));
  await page.route("**/api/auth/start?*", async (route) => {
    const target = new URL(route.request().url());
    expect(target.searchParams.get("return_to")).toBe("/cockpit?v=map&kind=projects");
    await route.fulfill({
      status: 302,
      headers: { location: "/cockpit?v=map&kind=projects&auth_error=cancelled" },
    });
  });
  await page.goto("/cockpit?v=map&kind=projects");
  await expect(page.getByRole("alert")).toHaveText("你已取消登录；没有任何内容发生变化。");
  await expect(page.getByRole("link", { name: "继续登录" })).toHaveAttribute(
    "href", "/api/auth/start?return_to=%2Fcockpit%3Fv%3Dmap%26kind%3Dprojects",
  );
  await expect(page.getByLabel("账号 ID")).toHaveCount(0);
  await expect(page.getByLabel("密码")).toHaveCount(0);

  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => route.fulfill({ status: 503, contentType: "application/json", body: "{}" }));
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "无法确认当前会话" })).toBeVisible();
  await expect(page.getByText("这是连接故障，不是“未登录”")).toBeVisible();
});

test("SPA fallback and query survive a direct non-root URL", async ({ page }) => {
  await page.goto("/non-existent-spa-route?x=1");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("待我处理");
  await expect(page).toHaveURL(/\/non-existent-spa-route$/);
});

test("390px layout remains usable and keyboard focus is visible", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/milestones/m1");
  await expect(page.getByRole("main")).toBeVisible();

  const preview = page.getByRole("link", { name: "进入主界面" });
  const box = await preview.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.height).toBeGreaterThanOrEqual(44);

  await page.keyboard.press("Tab");
  const focused = page.locator(":focus-visible");
  await expect(focused).toHaveCount(1);
  expect(await focused.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe("none");
});
