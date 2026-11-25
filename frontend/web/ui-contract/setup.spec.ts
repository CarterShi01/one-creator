import { expect, test } from "@playwright/test";
import type { AgentSetupContract } from "@oc/contract/agent-setup";
import { mockDispatchApi, mockProbeApi, mockM5Api, setupContractV3 } from "./fixtures";

const dispatch: NonNullable<AgentSetupContract["dispatch"]> = {
  role: "work/claim",
  tools: { register: "work/claim/register-agent", next: "work/claim/next-task", report: "work/claim/report-progress",
    ask: "work/claim/ask-human", submit: "work/claim/submit-task", release: "work/claim/release-task" },
  when: "Only when your person tells you to take work from OC.",
  instruction: "Open OC through its connector, enter work/claim and call next-task with your agent id.",
};

/** What servers sent while an Agent was expected to arrange its own waking; read, then dropped. */
const legacyWaking = {
  capability_tiers: [
    { id: "connected", rank: 1, meaning: "MCP only" },
    { id: "notified", rank: 2, meaning: "MCP and notification" },
  ],
  entry_targets: [{ id: "workbuddy", label: "WorkBuddy", default_install_tier: "notified",
    available_tiers: ["connected", "notified"],
    connection: { state: "supported", mode: "mcp-oauth", template: "integrations/desktop-agents/workbuddy.mcp.json.example" },
    notification: { state: "supported", mode: "provider-message", adapter: "workbuddy-local-assistant",
      delivery_semantics: "provider-accepted", requires: ["user.localassistant.invokable"] },
    wake: { levels: ["provider", "heartbeat", "human"], default: "provider", source: "vendor-docs", verified: false } }],
  dispatch: { ...dispatch, wake_levels: [{ id: "heartbeat", meaning: "A scheduled task asks OC for work." }],
    steps: ["Pick the strongest wake level this Agent supports."],
    heartbeat: { suggested_minutes: 180, choices: [{ id: "balanced", minutes: 180, meaning: "Every few hours." }],
      instruction: "call next-task with agent \"{agent}\"", cost_notice: "Every check uses quota." },
    one_tap: { instruction: "call next-task" } },
};

type SetupFixture = Omit<AgentSetupContract, "platforms"> & {
  /** Older servers sent three rows of nulls for an unpublished optional Client. */
  platforms: Array<Omit<AgentSetupContract["platforms"][number], "bootstrap_command" | "enrollment_command">
    & { bootstrap_command: string | null; enrollment_command: string | null }>;
};

/**
 * What servers sent before round two (`oc.agent-setup/1`), still read by the page:
 * `available` = the optional Client was published, `legacy` = the shape before direct MCP led.
 * The current contract is `setupContractV3` (fixtures.ts).
 */
function setupContract(origin: string, available = true, legacy = false): SetupFixture {
  const codex = { id: "codex" as const, label: "Codex", connection_name: "oc" as const,
    add_command: `codex mcp add oc --url ${origin}/mcp`, login_command: "codex mcp login oc",
    completion: "codex mcp list reports OAuth and a new session can read one OC object" };
  const claude = { id: "claude" as const, label: "Claude Code", connection_name: "oc" as const,
    add_command: `claude mcp add --transport http oc ${origin}/mcp`, login_command: "/mcp",
    completion: "Run /mcp inside Claude Code and authenticate in the browser" };
  return {
    schema_version: "oc.agent-setup/1", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    software: { state: available ? "available" : legacy ? "unavailable" : "not_offered", source: "selected_oc",
      version: available ? "1.2.3" : null, verification: "signed_or_pinned_release",
      reason: available ? null : "This OC does not offer the optional OC command-line Client." },
    ...(legacy ? {} : { connect: { preferred: "direct_mcp" as const, summary: "One MCP endpoint and one browser consent.",
      steps: [`Add ${origin}/mcp`, "Start the MCP sign-in", "Call work/claim/register-agent once"],
      not_needed: ["OC Client", "a local OC"] } }),
    direct_mcp: { schema: "oc.direct-mcp-setup/1", endpoint: `${origin}/mcp`,
      transport: "streamable-http", authorization: "oauth-authorization-code-pkce",
      browser_confirmation: true, clients: legacy ? [codex] : [claude, codex],
      ...(legacy ? {} : { generic: "Add the endpoint as a streamable-http MCP server named oc.",
        after_connect: { tool: "work/claim/register-agent" as const, instruction: "Call register-agent once." } }) },
    ...(legacy ? legacyWaking : { dispatch }),
    platforms: (available || legacy ? ["linux", "macos", "windows"] : []).map((platform) => ({
      platform: platform as "linux" | "macos" | "windows",
      entrance_url: `${origin}/${platform === "windows" ? "oc.ps1" : "oc"}`,
      readme_url: `${origin}/setup`, bootstrap_command: available ? "Agent runs verified bootstrap" : null,
      enrollment_command: available ? "oc enroll --agent claude --mcp-only" : null,
      requirements: platform === "windows" ? ["Agent Client uses the existing WSL environment"] : ["Existing Agent environment"],
    })),
    agents: [{ name: "claude", label: "Claude Code", mcp: "supported", native_daily_sessions: "unsupported",
      ...(legacy ? { wake: { levels: ["session", "heartbeat", "human"], default: "heartbeat", source: "vendor-docs", verified: false } } : {}) }],
    consent: { mcp: { required: true, scope: "当前机器和当前 Agent 的 MCP 访问" } },
    authorization: { authority: "selected_oc", request_path: "/v1/account/device-authorizations",
      exchange_path: "/v1/account/device-authorizations/exchange", browser_path: "/link",
      continuation: "one_time_code_to_requesting_agent" },
    limitations: ["原生 IDE 自动 Session 捕获不支持。"],
  };
}

test("public setup is anonymous and sends existing Agents to their own environment, not desktop installation", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const privateRequests: string[] = [];
  page.on("request", (request) => {
    if (/\/v1\/(me|account\/device-authorizations)\b/.test(request.url())) privateRequests.push(request.url());
  });
  await page.route("**/api/setup", (route) => {
    expect(route.request().headers().cookie).toBeUndefined();
    return route.fulfill({ json: setupContractV3(new URL(route.request().url()).origin) });
  });
  await page.goto("/setup");
  await expect(page.getByRole("heading", { name: "把 Agent 接入这个 OC" })).toBeVisible();
  await expect(page.getByText("那台机器不需要安装 OC 应用。", { exact: false })).toBeVisible();
  // The exact commands for known Agents come first; nothing has to be discovered.
  const origin = new URL(page.url()).origin;
  await expect(page.locator('.oc-device-setup__commands [data-agent="claude"] pre')).toHaveText(`claude mcp add --transport http oc ${origin}/mcp`);
  await expect(page.locator('.oc-device-setup__commands [data-agent="codex"] pre')).toHaveText(`codex mcp add oc --url ${origin}/mcp\ncodex mcp login oc`);
  await page.getByRole("button", { name: "复制给 Agent 的指令" }).click();
  await expect(page.getByRole("button", { name: "已复制指令" })).toBeVisible();
  const instruction = await page.evaluate(() => navigator.clipboard.readText());
  expect(instruction).toContain(`${origin}/mcp`);
  expect(instruction).toContain("streamable-http");
  // The server's own sentence: the same words on every OC page.
  expect(instruction).toContain(`${origin}/setup`);
  expect(instruction).toContain("work/claim/register-agent");
  expect(instruction).not.toMatch(/--managed|--confirmed|--mcp-only|Provider Host/);
  expect(instruction).not.toContain("oc.enjoyapier.cloud");
  await expect(page.getByRole("status")).toContainText("现在粘贴到 Agent 的对话里。");
  // Three plain steps, and nothing about an Agent arranging to wake itself.
  for (const step of ["接入", "登记", "领取任务"]) {
    await expect(page.getByRole("heading", { level: 2, name: step, exact: true })).toBeVisible();
  }
  await expect(page.getByText("也不需要为 OC 设置定时任务或钩子", { exact: false })).toBeVisible();
  await expect(page.getByText(/唤醒方式|查看频率|每 \d+ 分钟|厂商消息/)).toHaveCount(0);
  expect(instruction).not.toMatch(/唤醒|定时任务|钩子|entry_targets|next-task/);
  await page.getByText("能力边界与已知限制").click();
  await expect(page.getByText(/WorkBuddy|接收提醒/)).toHaveCount(0);
  await expect(page.getByText("原生 IDE 自动 Session 捕获不支持", { exact: false })).toBeVisible();
  await expect(page.getByText(/oc agent|--managed|托管执行|Provider Host/)).toHaveCount(0);
  await expect(page.getByRole("link", { name: "打开 OC 应用" })).toHaveCount(0);
  expect(privateRequests).toEqual([]);
});

test("the page shows only direct MCP: two Agents' commands, one sentence, nothing reported missing", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.route("**/api/setup", (route) => route.fulfill({
    json: setupContractV3(new URL(route.request().url()).origin),
  }));
  await page.goto("/setup");
  await expect(page.locator(".oc-device-setup__commands article")).toHaveCount(2);
  await expect(page.locator(".oc-device-setup__alert")).toHaveCount(0);
  await expect(page.getByText(/不可用|尚未发布|命令行入口|oc enroll/)).toHaveCount(0);
  await page.getByRole("button", { name: "复制给 Agent 的指令" }).click();
  const instruction = await page.evaluate(() => navigator.clipboard.readText());
  expect(instruction).toContain("不要向我要密码或 token");
  await expect(page.getByRole("link", { name: "机器可读安装合同（JSON）" })).toBeVisible();
});

test("the contract of an older server is still read: its null rows are dropped and Codex still connects directly", async ({ page }) => {
  await page.route("**/api/setup", (route) => route.fulfill({
    json: setupContract(new URL(route.request().url()).origin, false, true),
  }));
  await page.goto("/setup");
  await expect(page.locator(".oc-device-setup__commands article")).toHaveCount(1);
  await expect(page.locator('.oc-device-setup__commands [data-agent="codex"] pre')).toContainText("codex mcp login oc");
  // Its optional-Client fields are dropped, not reported.
  await expect(page.locator(".oc-device-setup__alert")).toHaveCount(0);
  await expect(page.getByText(/命令行入口|oc enroll/)).toHaveCount(0);
});

test("an older server's published optional Client is not offered any more", async ({ page }) => {
  await page.route("**/api/setup", (route) => route.fulfill({ json: setupContract(new URL(route.request().url()).origin) }));
  await page.goto("/setup");
  await expect(page.locator(".oc-device-setup__commands article")).toHaveCount(2);
  await expect(page.getByText(/命令行入口|oc enroll/)).toHaveCount(0);
});

for (const fixture of ["missing", "html-fallback", "cross-origin", "credential-url", "malformed", "command-token"]) {
  test(`setup rejects ${fixture} and offers an honest retry`, async ({ page }) => {
    await page.route("**/api/setup", (route) => {
      if (fixture === "missing") return route.fulfill({ status: 503, json: { error: "setup_unavailable" } });
      if (fixture === "html-fallback") return route.fulfill({ body: "<html>Documentation</html>", contentType: "text/html" });
      const origin = new URL(route.request().url()).origin;
      const row = setupContractV3(fixture === "cross-origin" ? "https://attacker.test"
        : fixture === "credential-url" ? "https://user:secret@attacker.test" : origin);
      if (fixture === "malformed") (row.consent.mcp as { required: boolean }).required = false;
      // A command the server made up (here one carrying a token) is never shown.
      if (fixture === "command-token") row.direct_mcp.clients[1]!.lines = [`curl '${origin}/oc?token=secret' | bash`];
      return route.fulfill({ json: row });
    });
    await page.goto("/setup");
    await expect(page.getByRole("alert")).toContainText("安装合同暂不可用");
    await expect(page.getByRole("button", { name: "重试安装合同" })).toBeVisible();
    await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toHaveCount(0);
    await expect(page.locator('a[href*="attacker.test"]')).toHaveCount(0);
  });
}

test("private 接入新 Agent tab uses its configured selected OC, with no hardcoded official-instance fallback", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  // The selected OC is the deployment's announced public origin (`/v1/server-info`).
  await page.route("**/v1/server-info", (route) => route.fulfill({ json: {
    schema: "oc.server-info/1", product_version: "ui-contract", api_contract: 1,
    official_origin: "https://contextoctopus.example", public_origin: "https://selected.example.test",
  } }));
  await mockDispatchApi(page);
  // The server builds the contract from that public origin.
  await page.route("**/v1/distribution/setup", (route) => route.fulfill({ json: setupContractV3("https://selected.example.test") }));
  await page.goto("/cockpit?v=agent&agent_view=connect");
  const connect = page.getByRole("article", { name: "接入 Agent" });
  // The page names the OC it connects to, and every copyable line is built from that address.
  await expect(connect.locator(".oc-connect__at code")).toHaveText("https://selected.example.test");
  await expect(connect.locator(".oc-connect__where")).toHaveText("你的私有云");
  await expect(connect.locator('.oc-connect__step [data-agent="claude"] code')).toHaveText("claude mcp add --transport http oc https://selected.example.test/mcp");
  await connect.locator(".oc-connect__others summary").click();
  await expect(connect.locator('[data-agent="codex"] code')).toContainText("codex mcp add oc --url https://selected.example.test/mcp");
  await expect(connect.locator('[data-agent="other"]')).toContainText("https://selected.example.test/mcp");
  await expect(connect).not.toContainText("--managed");
  await expect(connect).not.toContainText("oc agent");
  await expect(connect.getByRole("link", { name: "查看完整接入说明" })).toHaveAttribute("href", "https://selected.example.test/setup");
  await expect(connect).not.toContainText("oc.enjoyapier.cloud/setup");
});

test("the 接入 page names the address problem instead of offering a wrong line to copy", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockDispatchApi(page);
  await page.route("**/v1/server-info", (route) => route.fulfill({ json: {
    schema: "oc.server-info/1", product_version: "ui-contract", api_contract: 1, official_origin: null, public_origin: "https://a.example.test",
  } }));
  // 1. The server refuses to publish a plain-HTTP public address.
  await page.route("**/v1/distribution/setup", (route) => route.fulfill({ status: 422,
    json: { error: "invalid_setup_origin", origin: "http://203.0.113.8", detail: "invalid_setup_origin http://203.0.113.8" } }));
  await page.goto("/cockpit?v=agent&agent_view=connect");
  const connect = page.getByRole("article", { name: "接入 Agent" });
  const problem = connect.getByRole("alert");
  await expect(problem).toContainText("http://203.0.113.8");
  await expect(problem).toContainText("只能通过 HTTPS 接入");
  await expect(connect.getByRole("button", { name: "复制", exact: true })).toHaveCount(0);
  await expect(problem.getByRole("button", { name: "重新读取" })).toBeVisible();
  // 2. Two different addresses: nothing to copy, and both are named.
  await page.unroute("**/v1/distribution/setup");
  await page.route("**/v1/distribution/setup", (route) => route.fulfill({ json: setupContractV3("https://b.example.test") }));
  await problem.getByRole("button", { name: "重新读取" }).click();
  await expect(connect.getByRole("alert")).toContainText("https://b.example.test");
  await expect(connect.getByRole("alert")).toContainText("https://a.example.test");
  await expect(connect.getByRole("button", { name: "复制", exact: true })).toHaveCount(0);
});

test("setup tolerates an older contract with the retired managed tier, wake levels and entry targets", async ({ page }) => {
  await page.route("**/api/setup", (route) => {
    const origin = new URL(route.request().url()).origin;
    const row = setupContract(origin, false, true) as unknown as Record<string, unknown>;
    row.provider = { state: "unavailable", server_url: null };
    (row.capability_tiers as unknown[]).push({ id: "managed", rank: 3, meaning: "Declared Session control" });
    (row.consent as Record<string, unknown>).host = { required: true, optional: true, scope: "后台执行" };
    (row.agents as Record<string, unknown>[])[0]!.managed_entry = "oc agent claude";
    return route.fulfill({ json: row });
  });
  await page.goto("/setup");
  await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "接入", exact: true })).toBeVisible();
  // Nothing an older server said about waking an Agent reaches the page.
  await expect(page.getByText(/唤醒方式|查看频率|WorkBuddy|接收提醒/)).toHaveCount(0);
  await expect(page.getByText(/oc agent|--managed|托管执行/)).toHaveCount(0);
});

for (const width of [390, 1440]) {
  test(`setup remains keyboard-accessible and bounded at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/api/setup", (route) => route.fulfill({
      json: setupContractV3(new URL(route.request().url()).origin),
    }));
    await page.goto("/setup");
    await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toBeVisible();
    await page.getByText("能力边界与已知限制").click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.getByRole("button", { name: "复制给 Agent 的指令" }).focus();
    await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toBeFocused();
  });
}
