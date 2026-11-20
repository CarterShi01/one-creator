import { expect, test } from "@playwright/test";
import { m9DispatchFixture, mockDispatchApi, mockM5Api, mockProbeApi } from "./fixtures";

test("the Agent setup drawer leads with the exact commands and offers no launcher or Host commands", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockDispatchApi(page);
  const retired: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (/^\/v1\/(hands|runtime-center|automation)\b/.test(path)) retired.push(path);
  });
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await page.getByRole("button", { name: "＋ 接入 Agent" }).click();
  const drawer = page.getByRole("complementary", { name: "接入 Agent" });
  // Connecting is said for what it is, and the command a person runs comes first.
  await expect(drawer).toContainText("一个 MCP 地址，和你在浏览器里同意一次");
  await expect(drawer.locator(".oc-agent-setup-command")).toHaveCount(3);
  await expect(drawer.locator('[data-agent="claude"] code')).toContainText("claude mcp add --transport http oc ");
  await expect(drawer.locator('[data-agent="codex"] code')).toContainText("codex mcp login oc");
  await expect(drawer.getByRole("button", { name: "复制命令", exact: true })).toHaveCount(2);
  // One sentence remains for any other Agent, and it names the registration step.
  await expect(drawer.getByRole("button", { name: "复制给 Agent", exact: true })).toBeVisible();
  await expect(drawer.locator('[data-agent="other"] code')).toContainText("work/claim/register-agent");
  await expect(drawer.locator('[data-agent="other"] code')).toContainText("streamable-http");
  await expect(drawer).not.toContainText(/oc agent|--managed|--background|常驻 Agent 适配|Provider Host|oc enroll/);
  expect(retired).toEqual([]);
});

test("an Agent the person allowed is listed at once, marked as not yet registered, and cannot be probed", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockDispatchApi(page, {
    ...m9DispatchFixture,
    agents: [
      { ...m9DispatchFixture.agents[0]!, registered: true },
      { agent_key: "connection-0123456789abcdef01234567", agent: "mcp", label: "Claude Code", wake_detail: "",
        projects: [], state: "needs_reminder", wake_level: "human", heartbeat_minutes: null,
        last_seen_at: null, idle_seconds: null, last_wake_latency_seconds: null, probe_pending: false,
        registered: false, connected_at: "2026-11-20T09:00:00Z" },
    ],
  } as unknown as typeof m9DispatchFixture);
  await page.goto("/cockpit?v=agent&agent_view=connections");
  const cards = page.locator(".oc-agent-card");
  await expect(cards).toHaveCount(2);
  const fresh = page.locator('.oc-agent-card[data-registered="false"]');
  await expect(fresh).toHaveCount(1);
  await expect(fresh.locator(".oc-agent-chip")).toHaveText("已连接");
  await expect(fresh).toContainText("你已经允许它连接");
  await expect(fresh).toContainText("尚未登记");
  // Nothing about it is guessed, and there is nothing to probe yet.
  await expect(fresh.getByRole("button", { name: "叫一声" })).toHaveCount(0);
  await expect(cards.first().getByRole("button", { name: "叫一声" })).toBeVisible();
  await expect(page.getByText("其中 1 个尚未登记", { exact: false })).toBeVisible();
  await fresh.locator(".oc-agent-card__title").click();
  const detail = page.locator(".oc-agent-detail");
  await expect(detail).toContainText("work/claim/register-agent");
  await expect(detail).toContainText("成员与凭证");
  await expect(detail.locator("code")).toHaveCount(0);
});
