import { expect, test } from "@playwright/test";
import { mockM6TodayApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM6TodayApi(page);
});

test("empty Provider observations explain independent use without native chat controls", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") writes.push(request.url()); });
  await page.route("**/v1/resident/{providers,connections?*}", (route) => route.fulfill({ json: {
    schema: "oc.resident-connections-page/1", providers: [], connections: [], partial: false, sources: [], observed_at: null,
  } }));
  await page.goto("/cockpit?v=agent&agent_view=providers");
  await expect(page.getByRole("heading", { name: "尚未连接外部 Agent" })).toBeVisible();
  const surface = page.getByRole("region", { name: "外部 Agent 能力", exact: true });
  await expect(surface).toContainText("不会自动安装执行引擎");
  await expect(surface.getByRole("textbox")).toHaveCount(0);
  await surface.getByRole("button", { name: "查看 Agent 接入" }).click();
  await expect(page).toHaveURL(/v=agent&agent_view=connections/);
  expect(writes).toEqual([]);
});

test("unreachable reports are not confused with an empty Provider list and can retry", async ({ page }) => {
  let unavailable = true;
  await page.route("**/v1/resident/{providers,connections?*}", (route) => unavailable
    ? route.fulfill({ status: 503, json: { error: "report_unavailable" } })
    : route.fulfill({ json: { schema: "oc.resident-connections-page/1", providers: [], connections: [], partial: false, sources: [], observed_at: null } }));
  await page.goto("/cockpit?v=agent&agent_view=providers");
  await expect(page.getByRole("alert")).toContainText("这不是“没有接入”");
  await expect(page.getByRole("heading", { name: "尚未连接外部 Agent" })).toHaveCount(0);
  unavailable = false;
  await page.getByRole("button", { name: "重新读取", exact: true }).click();
  await expect(page.getByRole("heading", { name: "尚未连接外部 Agent" })).toBeVisible();
});

test("Provider deep link preserves its opaque context across refresh", async ({ page }) => {
  const context = "project://algorithm_practice/context/resources/memory.md";
  await page.goto(`/cockpit?v=agent&agent_view=providers&provider_target=${encodeURIComponent(context)}`);
  await expect(page.getByRole("heading", { name: "Agent 能力", exact: true })).toBeVisible();
  await expect(page.getByText(context, { exact: true })).toBeVisible();
  await page.reload();
  expect(new URL(page.url()).searchParams.get("provider_target")).toBe(context);
  await expect(page.getByText(context, { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "外部 Agent 能力", exact: true }).getByRole("textbox")).toHaveCount(0);
});

test("degraded stale partial reports remain observations rather than start authority", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST") writes.push(request.url()); });
  await page.route("**/v1/resident/{providers,connections?*}", (route) => route.fulfill({ json: {
    schema: "oc.resident-connections-page/1", observed_at: "2026-09-06T09:30:00Z", partial: true, sources: [],
    providers: [{ ref: "resident-provider://independent", kind: "external", display_name: "Independent Provider", state: "degraded", control_mode: "agent-reported", offers: ["connection.application"], supported_actions: ["read"], observed_at: "2026-09-06T09:30:00Z", freshness: { state: "stale" } }],
    connections: [{ ref: "resident-connection://independent/mcp", provider_ref: "resident-provider://independent", name: "共同 MCP", state: "unknown", freshness: { state: "stale" } }],
  } }));
  await page.goto("/cockpit?v=agent&agent_view=providers");
  await expect(page.getByRole("heading", { name: "Independent Provider" })).toBeVisible();
  await expect(page.getByText("degraded · agent-reported · freshness: stale")).toBeVisible();
  await expect(page.getByText("部分上报尚未读取，缺失状态不代表离线。")).toBeVisible();
  // An unrecognized reported state is normalized to "declared", never to an offline state.
  await expect(page.getByText("共同 MCP · declared · stale")).toBeVisible();
  await expect(page.getByRole("button", { name: /立即运行|启动|停止/ })).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("degraded · agent-reported · freshness: stale")).toBeVisible();
  expect(writes).toEqual([]);
});
