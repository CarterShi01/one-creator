import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "../../web/ui-contract/fixtures";
import { mockSharingApi, seedLocalShareReceipt } from "../../web/ui-contract/sharing-fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("mailbox and detail restore this instance's applied receipt with GET, even after expiry and refresh", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.instanceId = "instance-a";
  seedLocalShareReceipt(state, { id: "preview-a", target: "existing-a", expired: true });
  await page.goto("/cockpit?v=user");
  await expect(page.locator(".oc-sharing-local-summary")).toContainText("这台 OC：已导入");
  await expect(page.locator(".oc-sharing-local-summary")).toContainText("预览已到期");
  await page.getByRole("button", { name: /来自朋友的项目/ }).click();
  await expect(page.getByRole("heading", { name: "导入结果" })).toBeVisible();
  await expect(page.getByRole("region", { name: "在这台 OC 上的状态" })).toContainText("你在另一台 OC 上导入过，不代表这里也导入了");
  await expect(page.getByRole("button", { name: "导入为新项目" })).toHaveCount(0);
  expect(state.reads.some((path) => path === "/import/preview?id=preview-a")).toBe(true);
  expect(state.writes).toEqual([]);
  await page.reload();
  await expect(page.getByRole("heading", { name: "导入结果" })).toBeVisible();
  expect(state.writes).toEqual([]);
  await page.getByRole("button", { name: "打开导入的项目", exact: true }).click();
  await expect(page).toHaveURL(/v=projects&obj=project%3Aexisting-a$/);
});

test("an applied preview returned by default POST is still read-only when the optional local extension is absent", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.includeLocal = false;
  seedLocalShareReceipt(state, { id: "already-applied", target: "existing-a" });
  await page.goto("/cockpit?v=user&share=share-remote");
  await page.getByRole("button", { name: "下载并预览" }).click();
  await expect(page.getByRole("heading", { name: "导入结果" })).toBeVisible();
  await expect(page.getByRole("button", { name: "导入为新项目" })).toHaveCount(0);
  expect(state.previews.size).toBe(1);
  expect(state.writes.map((write) => write.path)).toEqual(["/import/preview"]);
  await page.getByRole("button", { name: "另存为一个新项目…" }).click();
  const copy = page.getByRole("region", { name: "另存为新项目", exact: true });
  await copy.getByRole("textbox", { name: "新项目的标识" }).fill("existing-a");
  await expect(copy.getByRole("button", { name: "预览新项目" })).toBeDisabled();
  await copy.getByRole("textbox", { name: "新项目的标识" }).fill("explicit-without-local");
  await copy.getByRole("button", { name: "预览新项目" }).click();
  await expect(page.getByRole("button", { name: "导入为新项目" })).toBeEnabled();
  expect(state.writes.at(-1)).toEqual({
    path: "/import/preview", body: { share_id: "share-remote", target_slug: "explicit-without-local" },
  });
});

test("a second Project copy requires an explicit different target and never replaces the existing receipt target", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { id: "original-receipt", target: "existing-a" });
  await page.goto("/cockpit?v=user&share=share-remote");
  await expect(page.getByRole("heading", { name: "导入结果" })).toBeVisible();
  await page.getByRole("button", { name: "另存为一个新项目…" }).click();
  const copy = page.getByRole("region", { name: "另存为新项目", exact: true });
  await copy.getByRole("textbox", { name: "新项目的标识" }).fill("existing-a");
  await expect(copy.getByRole("button", { name: "预览新项目" })).toBeDisabled();
  await copy.getByRole("textbox", { name: "新项目的标识" }).fill("new-copy");
  await copy.getByRole("button", { name: "预览新项目" }).click();
  await expect(copy).toContainText("已导入的项目「existing-a」");
  await page.getByRole("button", { name: "导入为新项目" }).click();
  await expect(page.getByRole("heading", { name: "结果：已导入" })).toBeVisible();
  expect(state.writes[0]).toEqual({ path: "/import/preview", body: { share_id: "share-remote", target_slug: "new-copy" } });
  expect(state.writes.filter((write) => write.path === "/import/commit")).toHaveLength(1);
  expect(state.local.result?.project_ref).toBe("project://new-copy");
  expect(state.previews.get("original-receipt")?.result?.project_ref).toBe("project://existing-a");
});

for (const status of ["unconfirmed", "partial"] as const) test(`${status} local receipt is shown as needing verification, not a fresh import`, async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { state: status, id: `preview-${status}` });
  await page.goto("/cockpit?v=user&share=share-remote");
  const local = page.getByRole("region", { name: "在这台 OC 上的状态", exact: true });
  await expect(local.getByRole("alert")).toContainText(status === "unconfirmed" ? "可能已经写入了内容" : "只导入了一部分");
  await expect(page.getByText("正在读取上次的预览", { exact: false })).toHaveCount(0);
  if (status === "partial") await expect(page.getByRole("button", { name: "导入为新项目" })).toHaveCount(0);
  else {
    await expect(page.getByRole("button", { name: "导入为新项目" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "另存为一个新项目…" })).toHaveCount(0);
  }
  expect(state.writes).toEqual([]);
});

test("an expired unapplied preview can only be renewed against its original target rather than silently selecting a new clone", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { state: "downloaded", id: "expired-ready", target: "original-target", expired: true });
  await page.goto("/cockpit?v=user&share=share-remote");
  await page.getByRole("button", { name: "关闭预览", exact: true }).click();
  await page.getByRole("button", { name: "重新预览" }).click();
  await expect(page.getByRole("button", { name: "导入为新项目" })).toBeEnabled();
  expect(state.writes).toEqual([{ path: "/import/preview", body: { share_id: "share-remote", target_slug: "original-target" } }]);
});

test("five declared expert packages support multiword and specialized harness queries without claiming model certification", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  await page.goto("/cockpit?v=team&team_view=market");
  const entries = page.getByRole("navigation", { name: "精选专家", exact: true });
  await expect(entries.getByRole("button")).toHaveCount(5);
  await expect(page.getByText("「适用的 Agent」是专家自己注明的", { exact: false })).toBeVisible();
  await page.getByRole("searchbox", { name: "场景与方法" }).fill("Codex 执行");
  await page.getByLabel("适用的 Agent", { exact: true }).fill("codex");
  await page.getByRole("button", { name: "查找" }).click();
  await expect(entries.getByRole("button")).toHaveCount(1);
  await expect(entries).toContainText("Codex 执行专家");
  await page.getByLabel("适用的 Agent", { exact: true }).fill("claude-code");
  await page.getByRole("button", { name: "查找" }).click();
  await expect(entries.getByRole("button")).toHaveCount(0);
  await page.getByRole("searchbox", { name: "场景与方法" }).fill("Claude 研究");
  await page.getByRole("button", { name: "查找" }).click();
  await expect(entries.getByRole("button")).toHaveCount(1);
  await expect(entries).toContainText("Claude 研究专家");
  expect(state.writes).toEqual([]);
});

test("captured market-native members are described as added content rather than as an approved typed draft", async ({ page }) => {
  const node = "oc.rt.profile.market.oc-codex-execution";
  await page.route("**/v1/team/roster", (route) => route.fulfill({ json: { roles: [{
    name: "oc-codex-execution", title: "Codex 执行专家", origin: "captured", hand: "codex", description: "专用执行方法",
    division: "", mcp: [], skills: [], compatible_harnesses: ["codex"],
    graph_version: { graph_id: "team", node_id: node, revision: "12", generation_uuid: "00000000-0000-4000-8000-000000000001", skill_node_ids: [], reference: "team/oc-codex-execution@12" },
  }], candidates: [], groups: {} } }));
  await page.route("**/v1/graph/node-history?*", (route) => route.fulfill({ json: { graph_id: "team", node_id: node, revisions: [] } }));
  await page.goto("/cockpit?v=team&obj=role%3Aoc-codex-execution");
  await expect(page.getByText("你添加的成员 / 内容", { exact: true })).toBeVisible();
  await expect(page.getByText("你批准的草案", { exact: true })).toHaveCount(0);
});
