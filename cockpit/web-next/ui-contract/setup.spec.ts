import { expect, test } from "@playwright/test";
import type { AgentSetupContract } from "@oc/contract/runtime-onboarding";
import { mockAgentCenter, mockProbeApi, mockM5Api } from "./fixtures";

function setupContract(origin: string, available = true): AgentSetupContract {
  return {
    schema_version: "oc.agent-setup/1", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    software: { state: available ? "available" : "unavailable", source: "selected_oc",
      version: available ? "1.2.3" : null, verification: "signed_or_pinned_release",
      reason: available ? null : "release_missing" },
    provider: { state: "unavailable", server_url: null },
    capability_tiers: [
      { id: "connected", rank: 1, meaning: "MCP only" },
      { id: "notified", rank: 2, meaning: "MCP and notification" },
      { id: "managed", rank: 3, meaning: "Declared Session control" },
    ],
    entry_targets: [{ id: "workbuddy", label: "WorkBuddy", default_install_tier: "notified",
      available_tiers: ["connected", "notified"],
      connection: { state: "supported", mode: "mcp-oauth", template: "integrations/desktop-agents/workbuddy.mcp.json.example" },
      notification: { state: "supported", mode: "provider-message", adapter: "workbuddy-local-assistant",
        delivery_semantics: "provider-accepted", requires: ["user.localassistant.invokable"] },
      management: { state: "unsupported", reason: "no-session-control-contract" } }],
    platforms: ["linux", "macos", "windows"].map((platform) => ({
      platform: platform as "linux" | "macos" | "windows",
      entrance_url: `${origin}/${platform === "windows" ? "oc.ps1" : "oc"}`,
      readme_url: `${origin}/setup`, bootstrap_command: available ? "Agent runs verified bootstrap" : null,
      enrollment_command: available ? "oc enroll --agent claude --mcp-only" : null,
      requirements: platform === "windows" ? ["Agent Client uses the existing WSL environment"] : ["Existing Agent environment"],
    })),
    agents: [{ name: "claude", label: "Claude Code", mcp: "supported", managed_entry: "oc agent claude",
      native_daily_sessions: "unsupported" }],
    consent: { mcp: { required: true, scope: "当前机器和当前 Agent 的 MCP 访问" },
      host: { required: true, optional: true, scope: "当前机器上的后台执行" } },
    authorization: { authority: "selected_oc", request_path: "/v1/account/device-authorizations",
      exchange_path: "/v1/account/device-authorizations/exchange", browser_path: "/link",
      continuation: "one_time_code_to_requesting_agent" },
    limitations: ["原生 IDE 自动 Session 捕获不支持；oc agent 受控启动不需重复接入。"],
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
    return route.fulfill({ json: setupContract(new URL(route.request().url()).origin) });
  });
  await page.goto("/setup");
  await expect(page.getByRole("heading", { name: "把指令交给你现有的 Agent" })).toBeVisible();
  await expect(page.getByText("只运行 Agent 的机器不需要安装 OC 桌面应用。", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "复制给 Agent 的指令" }).click();
  await expect(page.getByRole("button", { name: "已复制指令" })).toBeVisible();
  const instruction = await page.evaluate(() => navigator.clipboard.readText());
  expect(instruction).toContain(`${new URL(page.url()).origin}/api/setup`);
  expect(instruction).toContain("--mcp-only");
  expect(instruction).not.toContain("oc.enjoyapier.cloud");
  await expect(page.getByRole("heading", { name: "MCP 与执行授权是两件事" })).toBeVisible();
  await expect(page.getByText("Provider 暂不可用。MCP 接入不依赖 Provider，托管执行尚未就绪。")).toBeVisible();
  await expect(page.getByRole("heading", { name: "下一次 Session 的能力边界" })).toBeVisible();
  await expect(page.getByText("WorkBuddy：默认 notified", { exact: false })).toBeVisible();
  await expect(page.getByText("原生日常 Session 自动捕获不支持", { exact: false })).toBeVisible();
  await expect(page.getByRole("link", { name: "打开 OC 应用" })).toHaveCount(0);
  expect(privateRequests).toEqual([]);
});

test("missing release exposes unavailable software without commands or docs-success fallback", async ({ page }) => {
  await page.route("**/api/setup", (route) => route.fulfill({
    json: setupContract(new URL(route.request().url()).origin, false),
  }));
  await page.goto("/setup");
  await expect(page.getByRole("alert")).toContainText("安装软件不可用");
  await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toHaveCount(0);
  await page.getByText("Agent 安装入口与平台要求").click();
  await expect(page.locator("pre code")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "机器可读安装合同（JSON）" })).toBeVisible();
});

for (const fixture of ["missing", "html-fallback", "cross-origin", "credential-url", "malformed", "command-token"]) {
  test(`setup rejects ${fixture} and offers an honest retry`, async ({ page }) => {
    await page.route("**/api/setup", (route) => {
      if (fixture === "missing") return route.fulfill({ status: 503, json: { error: "setup_unavailable" } });
      if (fixture === "html-fallback") return route.fulfill({ body: "<html>Documentation</html>", contentType: "text/html" });
      const origin = new URL(route.request().url()).origin;
      const row = setupContract(fixture === "cross-origin" ? "https://attacker.test"
        : fixture === "credential-url" ? "https://user:secret@attacker.test" : origin);
      if (fixture === "malformed") row.consent.host.optional = false as true;
      if (fixture === "command-token") row.platforms[0]!.bootstrap_command = `curl '${origin}/oc?token=secret' | bash`;
      return route.fulfill({ json: row });
    });
    await page.goto("/setup");
    await expect(page.getByRole("alert")).toContainText("安装合同暂不可用");
    await expect(page.getByRole("button", { name: "重试安装合同" })).toBeVisible();
    await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toHaveCount(0);
    await expect(page.locator('a[href*="attacker.test"]')).toHaveCount(0);
  });
}

test("private Agent drawer uses its configured selected OC, with no hardcoded official-instance fallback", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  // The selected OC is the deployment's announced public origin (`/v1/server-info`).
  await page.route("**/v1/server-info", (route) => route.fulfill({ json: {
    schema: "oc.server-info/1", product_version: "ui-contract", api_contract: 1,
    official_origin: "https://contextoctopus.example", public_origin: "https://selected.example.test",
    workbench: { url: "https://runtime.example.test/", sso_enabled: false },
  } }));
  await mockAgentCenter(page);
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await page.getByRole("button", { name: "＋ 接入 Agent" }).click();
  const drawer = page.getByRole("complementary", { name: "接入 Agent" });
  await expect(drawer).toContainText("https://selected.example.test/api/setup");
  await expect(drawer).toContainText("--mcp-only");
  await expect(drawer.getByRole("link", { name: "查看所选 OC 的完整接入合同" })).toHaveAttribute("href", "https://selected.example.test/setup");
  await expect(drawer).not.toContainText("oc.enjoyapier.cloud/setup");
});

for (const width of [390, 1440]) {
  test(`setup remains keyboard-accessible and bounded at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/api/setup", (route) => route.fulfill({
      json: setupContract(new URL(route.request().url()).origin),
    }));
    await page.goto("/setup");
    await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toBeVisible();
    await page.getByText("Agent 安装入口与平台要求").click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.getByRole("button", { name: "复制给 Agent 的指令" }).focus();
    await expect(page.getByRole("button", { name: "复制给 Agent 的指令" })).toBeFocused();
  });
}
