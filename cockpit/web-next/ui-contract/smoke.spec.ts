import { expect, test, type Locator } from "@playwright/test";
import { m5SpacePageFixture, m8RoleMapFixture, m8TeamTreeFixture, m9AgentCenterFixture, m9RuntimeCenterFixture, mockEmptyHome, mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9WorkbenchApi, mockProbeApi } from "./fixtures";

function agentCenterWithRuntime(runtime: typeof m9RuntimeCenterFixture) {
  return { ...structuredClone(m9AgentCenterFixture), observed_at: runtime.observed_at, runtime };
}

async function expectTouchTarget(locator: Locator) {
  await expect(locator).toBeVisible();
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width).toBeGreaterThanOrEqual(44);
  expect(box!.height).toBeGreaterThanOrEqual(44);
}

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
  await expect(page.getByRole("link", { name: "进入主界面" })).toHaveAttribute("href", "/account");
  expect(consoleErrors).toEqual([]);
});

test("Account settings preserve private Workspace access without a Console dashboard", async ({ page }) => {
  await page.goto("/account");
  await expect(page.getByRole("heading", { level: 1, name: "Account & settings" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "My private brain", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open Workspace", exact: true })).toHaveAttribute(
    "href", "/api/home/cockpits/private-beijing-01/open",
  );
  await expect(page.getByRole("link", { name: "ContextOctopus Account settings" })).toHaveAttribute("href", "/account");
  await expect(page.getByRole("button", { name: /builder@example.com account menu/ })).toBeVisible();
  await expect(page.getByLabel("Data custody boundary")).toContainText("Your working data stays on your machine.");
  await expect(page.getByText("Keep the work. Change the agent.", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open in OC app" })).toHaveAttribute("href", "contextoctopus://account");
  await expect(page).toHaveTitle("Account · ContextOctopus");
});

test("Workspace keeps browser use and offers native and Account entry points", async ({ page }) => {
  await page.goto("/account");
  await page.getByRole("link", { name: "Workspace", exact: true }).evaluate((link) => link.setAttribute("href", "/cockpit"));
  await page.getByRole("link", { name: "Workspace", exact: true }).click();
  await expect(page).toHaveURL(/\/cockpit$/);
  await expect(page.getByRole("link", { name: "ContextOctopus Workspace home" })).toHaveAttribute("href", "/cockpit");
  await expect(page.getByRole("link", { name: "Open OC app", exact: true })).toHaveAttribute("href", "contextoctopus://open");
  await page.getByRole("button", { name: /account menu/ }).click();
  const accountLink = page.getByRole("link", { name: "Account & settings", exact: true });
  await expect(accountLink).toHaveAttribute("href", "/account");
  await accountLink.click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole("button", { name: /builder@example.com account menu/ })).toBeVisible();
});

test("Account settings preserve safe private Workspace health actions", async ({ page }) => {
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
  await expect(page.getByText("The private machine is waiting for this Account to confirm ownership.")).toBeVisible();

  status = "needs_attention";
  await page.reload();
  await expect(page.getByRole("link", { name: /Review Workspace/ })).toHaveAttribute(
    "href", "/api/home/cockpits/private-beijing-01/open",
  );
  await expect(page.getByText("Open the private Workspace to review the issue. Working data stays private.")).toBeVisible();
});

test("mobile Account settings keep the data-custody explanation in reading order", async ({ page }) => {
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

test("legacy application entry preserves intent without resurrecting the deployment funnel", async ({ page }) => {
  await page.goto("/app?intent=create-cockpit#source=legacy");
  await expect(page).toHaveURL(/\/account\?intent=create-cockpit#source=legacy$/);
  await expect(page.getByRole("heading", { name: "Account & settings" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Advanced server installation." })).toHaveCount(0);
});

test("server installation is a deliberate advanced path rather than default acquisition", async ({ page }) => {
  await page.goto("/account");
  await page.getByText("Advanced: unattended server installation", { exact: true }).click();
  await page.getByRole("link", { name: "Review server installation options" }).click();
  await expect(page).toHaveURL(/\/account\?advanced=server$/);
  await expect(page.getByRole("heading", { name: "Advanced server installation." })).toBeVisible();
  await expect(page.getByRole("button", { name: "Choose This computer" })).toHaveCount(0);
  await page.getByRole("button", { name: "Back to Your Workspace" }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole("link", { name: "Open Workspace", exact: true })).toBeVisible();
});

test("Account explains an expired sign-in and starts a clean retry", async ({ page }) => {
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
    "href", "/api/auth/start?return_to=%2Faccount",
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
    "href", "/api/auth/start?return_to=%2Faccount%3Fintent%3Dcreate-cockpit",
  );
});

test("a new Account starts in the same desktop app before choosing any placement", async ({ page }) => {
  await mockEmptyHome(page);
  await page.goto("/console");
  await expect(page.getByRole("heading", { name: "One app. Your OC." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download OC" }).first()).toHaveAttribute("href", "/#downloads");
  await expect(page.getByRole("link", { name: "Already installed? Open OC" })).toHaveAttribute("href", "contextoctopus://open");
  await expect(page.getByRole("button", { name: /Choose/ })).toHaveCount(0);
  await page.getByText("Advanced: unattended server installation", { exact: true }).click();
  await page.getByRole("link", { name: "Review server installation options" }).click();
  await page.getByRole("button", { name: "Choose New cloud server" }).click();
  await expect(page.getByRole("heading", { name: "Install your private Workspace." })).toBeVisible();
  await expect(page.getByText("You own the cloud account and bill")).toBeVisible();
  await expect(page.getByRole("link", { name: /Open cloud provider/ })).toHaveAttribute(
    "href", "https://marketplace.digitalocean.com/apps/contextoctopus",
  );
  await expect(page.getByText(/No cloud password/)).toBeVisible();
  await page.getByRole("button", { name: "Change location" }).click();

  await page.getByRole("button", { name: "Choose Existing server" }).click();
  await expect(page.getByRole("heading", { name: "Install your private Workspace." })).toBeVisible();
  await expect(page.getByText("Run the installer", { exact: true })).toBeVisible();
  await expect(page.getByText(/No cloud password/)).toBeVisible();
  await expect(page.getByText("contextoctopus-installer install --target existing-server")).toBeVisible();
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
  await page.getByRole("button", { name: "Return to Account" }).click();
  await expect(page.getByText("Personal Pro", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Explore Personal Pro" })).toHaveCount(0);
});

test("one-time Workspace claim stays out of request URLs and needs one ownership confirmation", async ({ page }) => {
  const requestedUrls: string[] = [];
  page.on("request", (request) => requestedUrls.push(request.url()));
  await page.goto("/console#claim=ABCD-EFGH");
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole("heading", { name: "Connect this Workspace." })).toBeVisible();
  await expect(page.getByText("New private brain").first()).toBeVisible();
  await expect(page.getByText("abababababababab…").first()).toBeVisible();
  expect(requestedUrls.some((url) => url.includes("ABCD-EFGH"))).toBe(false);
  await page.getByRole("button", { name: /Connect Workspace/ }).click();
  await expect(page.getByRole("heading", { name: "Account & settings" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("contextoctopus.pendingClaim"))).toBe(null);
});

test("Component preferences focus navigation without deleting or bundling Plan", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("button", { name: "Manage components" }).click();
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

  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("heading", { name: "Work is hidden in this Workspace." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Manage Components in Account settings" })).toHaveAttribute("href", "/account");
});

test("Space routes to Expert Teams when Projects is hidden", async ({ page }) => {
  await page.goto("/console");
  await page.getByRole("button", { name: "Manage components" }).click();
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

test("M6 shell exposes Agent as a primary destination and keeps Notebook inside Space", async ({ page }) => {
  await page.goto("/cockpit");
  const global = page.getByRole("navigation", { name: "业务导航" });
  for (const label of ["消息", "外部 Agent", "Agent", "空间", "系统"]) {
    await expect(global.getByRole("link", { name: label, exact: true })).toBeVisible();
  }
  await expect(global.getByRole("link", { name: /自动化|工作台/ })).toHaveCount(0);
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

test("Agent Runtime Center starts a Project Session without creating a Task", async ({ page }) => {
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
  await page.goto("/cockpit?v=agent");
  await page.getByRole("button", { name: "开始新工作" }).click();
  const dialog = page.getByRole("dialog", { name: "开始新工作" });
  await dialog.getByLabel("Project").selectOption("algorithm_practice");
  await expect(dialog.getByLabel("Workspace").locator("option")).toHaveCount(3);
  await dialog.getByLabel("Workspace").selectOption("workspace://fixture-alt");
  await expect(dialog.getByLabel("Agent")).toHaveValue("agent://founder");
  await expect(dialog.getByText("本次使用所选 Workspace · 不创建 Task")).toBeVisible();
  await dialog.getByRole("button", { name: "进入工作现场" }).click();
  await expect(page).toHaveURL(/v=agent.*agent_view=execution.*session=project-session-new/);
  expect(request).toMatchObject({
    project: "algorithm_practice", workspace_ref: "workspace://fixture-alt",
    provider_agent_ref: "agent://founder",
  });
  expect(request).not.toHaveProperty("task_id");
});

test("Agent Runtime Center keeps every Project visible and explains unavailable Workspace bindings", async ({ page }) => {
  const pending = structuredClone(m9RuntimeCenterFixture);
  (pending.projects as unknown as Array<Record<string, unknown>>).push({
    project: "one-creator", session_ready: false, enabled: false,
    max_concurrency: 1, default_runner_ref: null, revision: 0, workspace: null,
  });
  await page.route("**/api/agent-center?*", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify(agentCenterWithRuntime(pending)),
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
  await page.goto("/cockpit?v=agent");
  await page.getByRole("button", { name: "开始新工作" }).click();
  const dialog = page.getByRole("dialog", { name: "开始新工作" });
  await expect(dialog.getByLabel("Project").locator('option[value="one-creator"]')).toHaveCount(1);
  await dialog.getByLabel("Project").selectOption("one-creator");
  await expect(dialog.getByText("这个 Project 暂无可用 Workspace", { exact: true })).toBeVisible();
  await expect(dialog.getByText("已登记，尚未完成绑定", { exact: true })).toBeVisible();
  await expect(dialog.getByLabel("Workspace")).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "进入工作现场" })).toBeDisabled();
});

test("Agent Runtime Center explains an unavailable Agent source instead of looking empty or inert", async ({ page }) => {
  const unavailable = structuredClone(m9RuntimeCenterFixture);
  unavailable.partial = true;
  unavailable.sources.omnigent = {
    availability: "unavailable", observed_at: unavailable.observed_at,
    error: { code: "provider_unavailable", message: "Omnigent auth file has no usable credential" },
  };
  unavailable.resources.agents = [];
  unavailable.resources.hosts = [];
  unavailable.sessions = [];
  await page.route("**/api/agent-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(agentCenterWithRuntime(unavailable)) }));
  await page.goto("/cockpit?v=agent");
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
  await expect(tree.locator('[role="treeitem"][tabindex="0"]')).toHaveCount(1);
  const selectedProject = tree.getByRole("treeitem", { name: /algorithm_practice/ });
  await expect(selectedProject).toHaveAttribute("aria-current", "page");
  await selectedProject.focus();
  await page.keyboard.press("ArrowUp");
  const learning = tree.getByRole("treeitem", { name: /学习.*learning/ });
  await expect(learning).toBeFocused();
  await expect(learning).toHaveAttribute("tabindex", "0");
  await expect(selectedProject).toHaveAttribute("tabindex", "-1");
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

test("Project automation hands configuration to the Agent domain with project context", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=automation");
  await expect(page.getByRole("heading", { level: 2, name: "这个项目如何持续运行" })).toBeVisible();
  await page.getByRole("button", { name: "在 Agent 中打开自动化 →" }).click();
  await expect(page).toHaveURL(/v=agent&agent_view=automation&project=algorithm_practice/);
  await expect(page.getByRole("heading", { level: 1, name: "项目自动化" })).toBeVisible();
  await expect(page.locator("section.oc-m9-resource-actions").filter({ hasText: "项目自动执行" })).toBeVisible();
});

test("M6 Messages separates external information and records Message disposition", async ({ page }) => {
  await page.goto("/");
  const views = page.getByRole("navigation", { name: "消息视角" });
  await views.getByRole("link", { name: "外部消息" }).click();
  await expect(page).toHaveURL(/today_view=external/);
  await expect(page.getByRole("heading", { level: 1, name: "外部消息" })).toBeVisible();
  await expect(page.getByText("external-information · InfoInteractionOfficer")).toBeVisible();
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
  await page.getByRole("button", { name: "外部 Agent 能力" }).click();
  await expect(page).toHaveURL(/v=chat/);
  await expect(page.getByRole("heading", { name: "Agent 能力", exact: true })).toBeVisible();
  await expect(page.getByText("此处只展示 Provider 上报事实", { exact: false })).toBeVisible();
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
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await expect(page.getByRole("heading", { level: 1, name: "Agent 与连接" })).toBeVisible();
  const agents = page.getByRole("region", { name: "Agent 状态轨道" });
  await expect(agents.getByRole("button", { name: /Founder Agent/ })).toBeVisible();
  await expect(agents.getByRole("button", { name: /Pi/ })).toBeVisible();
  await page.getByRole("button", { name: "＋ 接入 Agent" }).click();
  await expect(page.getByRole("heading", { name: "让 Agent 接入 OC" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("当前部署尚未提供这项接入信息。");
  await expect(page.getByText("Agent 无法自动接入时", { exact: true })).toHaveCount(0);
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

test("reported Automation reads intent without offering native start control", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && request.url().includes("/api/resident/")) writes.push(request.url()); });
  await page.goto("/cockpit?v=agent&agent_view=automation&automation_view=schedules");
  await page.locator(".oc-m7-job-index > button").filter({ hasText: "每日复盘" }).click();
  await expect(page).toHaveURL(/job=resident-automation/);
  await page.getByText("任务意图", { exact: true }).click();
  await expect(page.getByText("复盘今日事实、判断和下一步。")).toBeVisible();
  for (const name of ["立即运行", "暂停", "恢复", "暂停排期", "恢复排期", "设置", "编辑", "删除"]) await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "＋ 安排任务" })).toBeDisabled();
  expect(writes).toEqual([]);
});

test("Automation with no Provider cannot create or imply an execution host", async ({ page }) => {
  await page.route("**/api/resident/automations", (route) => route.fulfill({ json: { schema: "oc.resident-automation-page/1", observed_at: "2026-09-04T12:00:00Z", providers: [], automations: [], partial: false, sources: [] } }));
  await page.goto("/cockpit?v=agent&agent_view=automation&automation_view=schedules");
  await expect(page.getByText("当前没有自动化。", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "＋ 安排任务" })).toBeDisabled();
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
  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => { probes += 1; return route.fulfill({ json: probes === 1 ? { login_required: true, authed: true, user: "founder", principal: { kind: "founder", id: "e2e" } } : { login_required: true, authed: false, user: null, principal: null } }); });
  await page.unroute("**/api/resident/connections");
  await page.route("**/api/resident/connections", (route) => route.fulfill({ status: 401, json: { error: "authentication_required" } }));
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
  await expect(page.getByText("固定已审证据优化 · SkillOpt", { exact: true })).toBeVisible();
  await expect(page.getByText(/proposal-only/).first()).toBeVisible();
  await page.getByRole("button", { name: "立即运行" }).click();
  await page.getByRole("button", { name: "确认执行" }).click();
  await expect(page.getByText(/立即运行 · 每日能力检查 · m8-routine-new/)).toBeVisible();
});

test("M8 Team source ingestion is retired in favor of Agent Knowledge", async ({ page }) => {
  await page.goto("/cockpit?v=map&kind=team&lens=review");
  await expect(page.getByRole("heading", { name: "从候选判断到声明治理" })).toBeVisible();
  await expect(page.getByText("来源证据由 Agent 知识同步进入 Team Draft", { exact: false })).toBeVisible();
  await expect(page.getByRole("heading", { name: "历史 Session 学习" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "知识同步", exact: true })).toBeVisible();
});

test("Team capability construction persists a record without starting a fixed Agent", async ({ page }) => {
  const task = {
    task_id: "ta_bbbbbbbbbbbbbbbbbbbbbbbb", title: "帮 Researcher 补上资料核验能力",
    brief: "帮 Researcher 补上资料核验能力，优先使用已有工具。", goal: "introduce",
    target_role: "architect", status: "active", stage: "inspect",
    pending_action: "选择或查找方案", updated_at: "2026-09-05T00:00:00Z",
    revision: 2, controller_generation: 1, candidate_count: 0, candidates: [], changes: [],
    validations: [], draft_ids: [], drafts: [], delivery_receipts: [], searches: [], events: [],
    steps: [{ id: "inspect", applicable: true, status: "current" }, { id: "prepare", applicable: true, status: "pending" }, { id: "validate", applicable: true, status: "pending" }, { id: "review", applicable: true, status: "pending" }, { id: "effective", applicable: true, status: "pending" }],
  };
  const starts: string[] = [];
  page.on("request", (request) => { if (/\/api\/team\/ops\/(assistant\/|acquisitions\/start)/.test(request.url())) starts.push(request.url()); });
  await page.route("**/api/team/ops/acquisitions", async (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { tasks: [] } });
    expect(route.request().postDataJSON()).toEqual({ brief: task.brief, target_role: "architect", goal: "introduce", title: task.brief });
    return route.fulfill({ status: 201, json: { task, created: true } });
  });
  await page.route("**/api/team/ops/acquisition?**", (route) => route.fulfill({ json: { task } }));
  await page.goto("/cockpit?v=map&kind=team&lens=build");
  await expect(page.getByRole("heading", { name: "告诉团队，你希望它接下来会什么" })).toBeVisible();
  await expect(page.getByLabel("标题")).toHaveCount(0);
  await expect(page.getByLabel("建设类型")).toHaveCount(0);
  await page.getByLabel("建设目标").fill(task.brief);
  await page.getByLabel("影响对象").selectOption("architect");
  await page.getByRole("button", { name: "开始准备 →" }).click();
  await expect(page).toHaveURL(/team_task=ta_bbbbbbbbbbbbbbbbbbbb/);
  await expect(page.getByRole("complementary", { name: "团队 Agent 协作" })).toContainText(task.task_id);
  await expect(page.getByText("执行会话属于外部 Provider。", { exact: false })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Agent 能力", exact: true })).toBeVisible();
  await expect(page.getByRole("list", { name: "能力建设进度" })).toContainText("准备方案");
  await page.reload();
  await expect(page.getByRole("complementary", { name: "团队 Agent 协作" })).toContainText(task.task_id);
  expect(starts).toEqual([]);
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
    draft_ids: [], drafts: [], delivery_receipts: [], searches: [], events: [],
    steps: [{ id: "inspect", applicable: true, status: "done" }, { id: "prepare", applicable: true, status: "current" }, { id: "validate", applicable: true, status: "pending" }, { id: "review", applicable: true, status: "pending" }, { id: "effective", applicable: true, status: "pending" }],
  };
  let selected = "";
  await page.route("**/api/team/ops/acquisition?**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ task }) }));
  await page.route("**/api/team/ops/acquisition/stage", async (route) => {
    selected = route.request().postDataJSON().component_id;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ task: { ...task, candidates: [{ ...candidate, status: "staged", kind: "skill", selected_component: components[7], components: [], files: [{ path: "SKILL.md", bytes: 120, preview: "Test first" }] }] } }) });
  });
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

test("M9 Agent Center exposes four focused views without Workbench or top-level Automation", async ({ page }) => {
  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("heading", { level: 1, name: "运行中心" })).toBeVisible();
  const views = page.getByRole("navigation", { name: "Agent 工作视角" });
  await expect(views.getByRole("link")).toHaveText(["运行中心", "Agent 与连接", "知识同步", "自动化"]);
  const global = page.getByRole("navigation", { name: "业务导航" });
  await expect(global.getByRole("link", { name: "Agent", exact: true })).toBeVisible();
  const primaryLinks = global.locator(".oc-application-navigation__domain-row > a");
  await expect(primaryLinks.filter({ hasText: /工作台|自动化/ })).toHaveCount(0);
});

test("M9 Agent Knowledge uses one Coverage protocol and exact-plan approval", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=knowledge");
  await expect(page.getByRole("heading", { level: 1, name: "知识同步" })).toBeVisible();
  await expect(page.getByLabel("统一同步语义")).toContainText("来源范围");
  await page.getByLabel("来源范围").selectOption("session|session-m9");
  await page.getByLabel("Project 落点").selectOption("project://algorithm_practice");
  await page.getByRole("button", { name: "生成更新计划" }).click();
  await expect(page).toHaveURL(/agent_view=knowledge&run=rrun_/);
  await expect(page.getByRole("heading", { level: 2, name: "精确更新计划" })).toBeVisible();
  await expect(page.getByText("写入 Project 上下文")).toBeVisible();
  await expect(page.getByText("a".repeat(64))).toBeVisible();
  await page.getByRole("button", { name: "批准这一版计划" }).click();
  await expect(page.getByText("已完成", { exact: true }).last()).toBeVisible();
  await expect(page.getByText("1 条 Owner 回执")).toBeVisible();
});

test("M9 Agent Knowledge deep links preserve the selected Session or Agent scope", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=knowledge&session=session-m9");
  await expect(page.getByLabel("来源范围")).toHaveValue("session|session-m9");
  await page.goto("/cockpit?v=agent&agent_view=knowledge&agent=agent%3A%2F%2Ffounder");
  await expect(page.getByLabel("来源范围")).toHaveValue("agent|agent://founder");
});

test("M9 Agent connections are Agent-first and reveal machines only as runtime locations", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await expect(page.getByRole("heading", { level: 1, name: "Agent 与连接" })).toBeVisible();
  const rail = page.getByRole("region", { name: "Agent 状态轨道" });
  await expect(rail.getByRole("button", { name: /Founder Agent.*1 个位置.*1 个工作现场/ })).toBeVisible();
  await expect(rail.getByRole("button", { name: /Codex.*1 个位置/ })).toBeVisible();
  await expect(page.getByText("machine://singapore-2")).toHaveCount(0);
  await rail.getByRole("button", { name: /Founder Agent/ }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Founder Agent" })).toBeVisible();
  await expect(page.getByText("machine://singapore-2")).toBeVisible();
  await page.getByText("1 个运行位置尚未承载 Agent", { exact: true }).click();
  await expect(page.getByText("New Studio", { exact: true })).toBeVisible();
  await expect(page.getByText("新建自动执行位", { exact: false })).toHaveCount(0);
});

test("M9 Agent automation keeps its fixed workspace read-only and confirms one Authority write", async ({ page }) => {
  let writes = 0;
  await page.unroute("**/api/projects/*/automation");
  await page.route("**/api/projects/*/automation", async (route) => {
    writes += 1;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, audit: { receipt_id: "m9-automation-write" } }) });
  });
  await page.goto("/cockpit?v=agent&agent_view=automation");
  await expect(page.getByRole("navigation", { name: "自动化类型" }).getByRole("link")).toHaveText(["项目自动执行", "定时任务"]);
  await page.getByRole("button", { name: /algorithm_practice.*project:algorithm_practice/i }).click();
  const actions = page.locator("section.oc-m9-resource-actions").filter({ hasText: "项目自动执行" });
  await expect(actions).toContainText("固定目录：");
  await expect(actions.getByLabel("工作目录")).toHaveCount(0);
  await page.getByRole("button", { name: "停用自动化" }).click();
  await expect(page.getByText("停用 algorithm_practice 自动化")).toBeVisible();
  await page.getByRole("button", { name: "确认执行" }).click();
  await expect(page.getByText("操作完成 · m9-automation-write")).toBeVisible();
  await expect(page.getByText("新建自动执行位", { exact: false })).toHaveCount(0);
  expect(writes).toBe(1);
});

test("M9 legacy Workbench and machine routes replace into Agent canonical URLs", async ({ page }) => {
  await page.goto("/cockpit?v=workbench&runtime_view=resources&runtime_resource=agent%3A%2F%2Ffounder");
  await expect(page).toHaveURL(/v=agent&agent_view=connections&agent=agent%3A%2F%2Ffounder/);
  await expect(page.getByRole("heading", { level: 2, name: "Founder Agent" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { level: 2, name: "Founder Agent" })).toBeVisible();
  await page.goto("/cockpit?v=onboarding&connection_view=add");
  await expect(page).toHaveURL(/v=agent&agent_view=connections/);
  await expect(page.getByRole("heading", { level: 1, name: "Agent 与连接" })).toBeVisible();
});

test("M9 Execution exposes only the Cockpit/provider boundary and preserves Task return", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305&origin=manual_created&entry=project.task");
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
  await page.goto("/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305&origin=automation&entry=today");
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
  await expect(page).toHaveURL(/v=agent.*agent_view=execution.*session=session-m9.*project=algorithm_practice.*task=305/);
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
  await page.route("**/api/agent-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(agentCenterWithRuntime(pageData)) }));
  await page.goto("/cockpit?v=agent");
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
  await expect(page).toHaveURL(/entry=agent.runtime/);
  await expect(page.getByRole("link", { name: "返回全部现场" })).toHaveAttribute("href", "/cockpit?v=agent");
  await expect(page.getByRole("link", { name: "查看关联 Task #305 →" })).toBeVisible();
  const providerFrameBox = await page.locator('iframe[title="OC Agent 执行现场"]').boundingBox();
  expect(providerFrameBox?.height).toBeGreaterThan(590);
  expect(providerFrameBox?.y).toBeGreaterThanOrEqual(96);
  await expect(page.frameLocator('iframe[title="OC Agent 执行现场"]').getByRole("heading", { name: "Omnigent Provider Fixture" })).toBeVisible();
  if (process.env.OC_CAPTURE_LAYOUT === "1") await page.screenshot({ path: "test-results/layout-runtime-session-return.png", fullPage: true });
  await page.getByRole("link", { name: "返回全部现场" }).click();
  await expect(page).toHaveURL(/\?v=agent$/);
  await expect(enter).toBeFocused();
  await page.getByRole("link", { name: "查看 Task #305 →" }).click();
  await expect(page).toHaveURL(/v=map.*obj=project%3Aalgorithm_practice.*task=305/);
  await expect(page.getByRole("heading", { name: "DP 状态定义复盘" })).toBeVisible();
});

test("M9 legacy top-level Automation replaces into Agent scheduled work", async ({ page }) => {
  await page.goto("/cockpit?v=automation");
  await expect(page).toHaveURL(/v=agent&agent_view=automation&automation_view=schedules/);
  await expect(page.getByRole("heading", { level: 1, name: "定时任务" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Agent 工作视角" }).getByRole("link")).toHaveText(["运行中心", "Agent 与连接", "知识同步", "自动化"]);
  await expect(page.getByRole("navigation", { name: "自动化类型" }).getByRole("link")).toHaveText(["项目自动执行", "定时任务"]);
  await expect(page.getByText("每日复盘", { exact: true }).first()).toBeVisible();
  await page.getByRole("navigation", { name: "自动化类型" }).getByRole("link", { name: "项目自动执行" }).click();
  await expect(page).toHaveURL(/v=agent&agent_view=automation/);
  await expect(page.getByRole("heading", { level: 1, name: "项目自动化" })).toBeVisible();
});

test("M9 service inventory failure does not block the personal Provider boundary", async ({ page }) => {
  const unavailable = structuredClone(m9RuntimeCenterFixture); unavailable.sources.omnigent = { availability: "unavailable", observed_at: unavailable.observed_at, error: { code: "provider_down", message: "Omnigent health probe failed" } };
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(unavailable) }));
  await page.goto("/cockpit?v=agent&agent_view=execution&session=session-m9");
  await expect(page.getByTitle("OC Agent 执行现场")).toHaveAttribute("src", "https://runtime.example.test/__oc/workbench/c/session-m9");
  await expect(page.frameLocator('iframe[title="OC Agent 执行现场"]').getByRole("heading", { name: "Omnigent Provider Fixture" })).toBeVisible();
});

test("M9 Agent connection selection survives refresh and Back", async ({ page }) => {
  // This contract deliberately performs four document/history navigations.
  // Keep each assertion at the shared strict timeout, but give the complete
  // multi-navigation journey enough wall-clock budget on a loaded test host.
  test.setTimeout(120_000);
  await page.goto("/");
  await page.goto("/cockpit?v=agent&agent_view=connections&agent=claude");
  await expect(page.getByRole("heading", { level: 2, name: "Founder Agent" })).toBeVisible();
  await page.reload(); await expect(page.getByRole("heading", { level: 2, name: "Founder Agent" })).toBeVisible();
  await page.getByRole("region", { name: "Agent 状态轨道" }).getByRole("button", { name: /Codex/ }).click();
  await expect(page).toHaveURL(/agent=codex/);
  await page.goBack();
  await expect(page).toHaveURL(/agent=claude/);
  await expect(page.getByRole("heading", { level: 2, name: "Founder Agent" })).toBeVisible();
});

test("M9 closes the final pending product Surface without a Legacy UI handoff", async ({ page }) => {
  await page.goto("/cockpit?v=agent&agent_view=execution&session=s-1&project=algorithm_practice&task=305#detail");
  await expect(page.getByRole("region", { name: "OC Agent 执行现场" })).toBeVisible();
  await expect(page.getByRole("link", { name: "返回运行中心" })).toHaveAttribute("href", "/cockpit?v=agent");
  await expect(page.getByRole("link", { name: "查看关联 Task #305 →" })).toBeVisible();
  await expect(page.getByRole("link", { name: "在现有 Cockpit 中继续" })).toHaveCount(0);
});

test("M5 completes the Project materials and execution reading journey", async ({ page }) => {
  test.slow();
  await page.goto("/cockpit?v=map&kind=projects");
  const learning = page.getByRole("treeitem", { name: /学习.*learning/ });
  await expect(learning).toHaveAttribute("aria-expanded", "false");
  const learningToggle = learning.locator(".oc-accessible-tree__toggle");
  await expect(learningToggle).toHaveAttribute("aria-hidden", "true");
  await learningToggle.click();
  await expect(learning).toHaveAttribute("aria-expanded", "true");
  await expect(page).toHaveURL("/cockpit?v=map&kind=projects");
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

test("Mobile Next primary controls keep 44px touch targets", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m");
  await expect(page.getByRole("heading", { level: 1, name: "消息" })).toBeVisible();

  const targets = [
    page.getByRole("link", { name: "ContextOctopus 移动工作台首页" }),
    page.getByRole("button", { name: "退出" }),
    page.getByRole("button", { name: "在这台 iPhone 开启通知" }),
    page.getByRole("button", { name: "去聊天" }),
    page.getByRole("button", { name: "两小时后提醒" }),
    ...await page.getByRole("navigation", { name: "Mobile Next 导航" }).getByRole("link").all(),
  ];
  for (const target of targets) await expectTouchTarget(target);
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
