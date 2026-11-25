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
  await page.getByRole("group", { name: "功能区" }).getByRole("button", { name: "接入 Agent", exact: true }).click();
  const drawer = page.getByRole("region", { name: "接入 Agent" });
  // Connecting is said for what it is, and the command a person runs comes first.
  await expect(drawer).toContainText("一句话或一条命令，和你在浏览器里同意一次");
  await expect(drawer.locator(".oc-agent-setup-command")).toHaveCount(4);
  await expect(drawer.locator('[data-agent="claude"] code')).toContainText("claude mcp add --transport http oc ");
  await expect(drawer.locator('[data-agent="codex"] code')).toContainText("codex mcp login oc");
  await expect(drawer.getByRole("button", { name: "复制命令", exact: true })).toHaveCount(2);
  // An Agent connected by its own configuration has no command, only what to do.
  await expect(drawer.locator('[data-agent="hermes"] code')).toHaveCount(0);
  await expect(drawer.locator('[data-agent="hermes"]')).toContainText("hermes mcp login oc");
  // No registration step: the kind and role are picked once, on the consent page.
  await expect(drawer.getByRole("heading", { name: "连接成功后", exact: true })).toHaveCount(0);
  await expect(drawer.getByRole("button", { name: "复制登记指引", exact: true })).toHaveCount(0);
  await expect(drawer).toContainText("同意页上选好它是哪个 Agent");
  // One sentence remains for any other Agent.
  await expect(drawer.getByRole("button", { name: "复制给 Agent", exact: true })).toBeVisible();
  await expect(drawer.locator('[data-agent="other"] code')).not.toContainText("work/claim/register-agent");
  await expect(drawer.locator('[data-agent="other"] code')).toContainText("streamable-http");
  await expect(drawer).not.toContainText(/oc agent|--managed|--background|常驻 Agent 适配|Provider Host|oc enroll/);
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
  const cards = page.locator(".oc-agent-card");
  await expect(cards).toHaveCount(2);
  const fresh = page.locator('.oc-agent-card[data-registered="false"]');
  await expect(fresh).toHaveCount(1);
  await expect(fresh.locator(".oc-agent-chip")).toHaveText("已连接");
  await expect(fresh).toContainText("其他 Agent");
  await expect(fresh).not.toContainText("尚未登记");
  // Nothing about it is guessed.
  await expect(page.getByRole("button", { name: "叫一声" })).toHaveCount(0);
  await expect(page.getByText("尚未登记", { exact: false })).toHaveCount(0);
  await fresh.locator(".oc-agent-card__title").click();
  const detail = page.locator(".oc-agent-object");
  // No registration sentence any more; disconnecting it takes two steps (round two).
  await expect(detail.locator("code")).toHaveCount(0);
  await detail.getByRole("button", { name: "断开", exact: true }).click();
  await expect(detail).toContainText("断开后它的访问立即失效");
  await expect(detail.getByRole("button", { name: "确认断开" })).toBeVisible();
});
