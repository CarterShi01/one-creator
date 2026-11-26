import { expect, test } from "@playwright/test";
import { m9DispatchFixture, mockDispatchApi, mockM5Api, mockProbeApi } from "./fixtures";

test("the 接入新 Agent tab leads with the exact commands and offers no launcher or Host commands", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockDispatchApi(page);
  const retired: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    // The page's Activity rail reads the change notices (/v1/automation/messages); nothing else under 自动化.
    if (/^\/v1\/(hands|runtime-center)\b|^\/v1\/automation\/(?!messages$)/.test(path)) retired.push(path);
  });
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await page.getByRole("navigation", { name: "Agent 资源" }).getByRole("link", { name: "接入 Agent", exact: true }).click();
  const connect = page.getByRole("article", { name: "接入 Agent" });
  // Where it connects comes first: this OC's own address (spec 8.1).
  await expect(connect.locator(".oc-connect__at code")).toHaveText(new URL(page.url()).origin);
  // Step 1 offers one way to copy; the first command the server lists is recommended.
  const steps = connect.locator(".oc-connect__step");
  await expect(steps).toHaveCount(2);
  const primary = steps.first().locator(":scope > div > .oc-connect-way");
  await expect(primary).toHaveCount(1);
  await expect(primary).toHaveAttribute("data-agent", "claude");
  await expect(primary.locator("code")).toContainText("claude mcp add --transport http oc ");
  await expect(connect.getByRole("button", { name: "复制", exact: true })).toHaveCount(1);
  // The other ways are folded: Codex's two lines, Hermes' own configuration, and the one sentence for any other Agent.
  const others = connect.locator(".oc-connect__others");
  await expect(others).not.toHaveAttribute("open", "");
  await others.locator("summary").click();
  await expect(others.locator('[data-agent="codex"] code')).toContainText("codex mcp login oc");
  await expect(others.locator('[data-agent="hermes"] code')).toHaveCount(0);
  await expect(others.locator('[data-agent="hermes"]')).toContainText("hermes mcp login oc");
  await expect(others.locator('[data-agent="other"]')).toContainText("streamable-http");
  await expect(others.locator('[data-agent="other"]')).not.toContainText("work/claim/register-agent");
  // No registration step: the kind and role are picked once, on the consent page.
  await expect(steps.nth(1)).toContainText("确认它是谁、允许它做什么");
  await expect(connect.getByRole("button", { name: "复制登记指引", exact: true })).toHaveCount(0);
  await expect(connect).not.toContainText(/oc agent|--managed|--background|常驻 Agent 适配|Provider Host|oc enroll/);
  // 已允许的访问 is folded too.
  await expect(connect.locator(".oc-connect__allowed")).not.toHaveAttribute("open", "");
  expect(retired).toEqual([]);
});

test("an Agent the person allowed is listed at once; a kind OC does not know reads 其他 Agent", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockDispatchApi(page, {
    ...m9DispatchFixture,
    agents: [
      { ...m9DispatchFixture.agents[0]!, registered: true },
      { agent_key: "connection-0123456789abcdef01234567", agent: "mcp", label: "Claude Code",
        projects: [], state: "needs_reminder", wake_level: "human",
        last_seen_at: null, idle_seconds: null,
        registered: false, connected_at: "2026-11-20T09:00:00Z" },
    ],
  } as unknown as typeof m9DispatchFixture);
  await page.goto("/cockpit?v=agent&agent_view=connections");
  const rows = page.getByRole("navigation", { name: "Agent 资源" }).locator("[data-agent-row]");
  await expect(rows).toHaveCount(2);
  const fresh = page.getByRole("navigation", { name: "Agent 资源" }).locator('[data-registered="false"]');
  await expect(fresh).toHaveCount(1);
  await fresh.click();
  const object = page.locator("article.oc-object");
  await expect(object.locator(".oc-object__title .oc-status")).toHaveText("已连接");
  await expect(object).toContainText("其他 Agent");
  await expect(fresh).not.toContainText("尚未登记");
  // Nothing about it is guessed.
  await expect(page.getByRole("button", { name: "叫一声" })).toHaveCount(0);
  await expect(page.getByText("尚未登记", { exact: false })).toHaveCount(0);
  await fresh.click();
  const detail = page.locator(".oc-agent-object");
  // No registration sentence any more; disconnecting it takes two steps (round two).
  await expect(detail.locator("code")).toHaveCount(0);
  // It has no MCP client id, so the ribbon offers no rename or disconnect for it (spec 9.6).
  await expect(page.getByRole("toolbar", { name: "功能区" }).locator('[data-action="agent/disconnect"]')).toHaveCount(0);
  await detail.getByRole("button", { name: "断开", exact: true }).click();
  await expect(detail).toContainText("断开后它的访问立即失效");
  await expect(detail.getByRole("button", { name: "确认断开" })).toBeVisible();
});
