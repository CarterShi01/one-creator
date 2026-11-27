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
  await expect(page.locator(".oc-sharing-local-summary")).toContainText("本实例 instance-a：已导入本实例");
  await expect(page.locator(".oc-sharing-local-summary")).toContainText("预览已到期");
  await page.getByRole("button", { name: /来自朋友的项目/ }).click();
  await expect(page.getByRole("heading", { name: "本实例导入回执" })).toBeVisible();
  await expect(page.getByRole("region", { name: "当前实例接收状态" })).toContainText("A 实例已导入不代表 B 实例已导入");
  await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toHaveCount(0);
  expect(state.reads.some((path) => path === "/import/preview?id=preview-a")).toBe(true);
  expect(state.writes).toEqual([]);
  await page.reload();
  await expect(page.getByRole("heading", { name: "本实例导入回执" })).toBeVisible();
  expect(state.writes).toEqual([]);
  await page.getByRole("button", { name: "打开本实例项目", exact: true }).click();
  await expect(page).toHaveURL(/v=projects&obj=project%3Aexisting-a$/);
});

test("an applied preview returned by default POST is still read-only when the optional local extension is absent", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.includeLocal = false;
  seedLocalShareReceipt(state, { id: "already-applied", target: "existing-a" });
  await page.goto("/cockpit?v=user&share=share-remote");
  await page.getByRole("button", { name: "下载并预览导入" }).click();
  await expect(page.getByRole("heading", { name: "本实例导入回执" })).toBeVisible();
  await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toHaveCount(0);
  expect(state.previews.size).toBe(1);
  expect(state.writes.map((write) => write.path)).toEqual(["/import/preview"]);
  await page.getByRole("button", { name: "明确复制到另一项目…" }).click();
  const copy = page.getByRole("region", { name: "明确新复制", exact: true });
  await copy.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("existing-a");
  await expect(copy.getByRole("button", { name: "预览另一份项目复制" })).toBeDisabled();
  await copy.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("explicit-without-local");
  await copy.getByRole("button", { name: "预览另一份项目复制" }).click();
  await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toBeEnabled();
  expect(state.writes.at(-1)).toEqual({
    path: "/import/preview", body: { share_id: "share-remote", target_slug: "explicit-without-local" },
  });
});

test("a second Project copy requires an explicit different target and never replaces the existing receipt target", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { id: "original-receipt", target: "existing-a" });
  await page.goto("/cockpit?v=user&share=share-remote");
  await expect(page.getByRole("heading", { name: "本实例导入回执" })).toBeVisible();
  await page.getByRole("button", { name: "明确复制到另一项目…" }).click();
  const copy = page.getByRole("region", { name: "明确新复制", exact: true });
  await copy.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("existing-a");
  await expect(copy.getByRole("button", { name: "预览另一份项目复制" })).toBeDisabled();
  await copy.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("new-copy");
  await copy.getByRole("button", { name: "预览另一份项目复制" }).click();
  await expect(copy).toContainText("旧目标 existing-a");
  await page.getByRole("button", { name: "按此预览导入新项目" }).click();
  await expect(page.getByRole("heading", { name: "服务器回执：imported" })).toBeVisible();
  expect(state.writes[0]).toEqual({ path: "/import/preview", body: { share_id: "share-remote", target_slug: "new-copy" } });
  expect(state.writes.filter((write) => write.path === "/import/commit")).toHaveLength(1);
  expect(state.local.result?.project_ref).toBe("project://new-copy");
  expect(state.previews.get("original-receipt")?.result?.project_ref).toBe("project://existing-a");
});

for (const status of ["unconfirmed", "partial"] as const) test(`${status} local receipt is shown as needing verification, not a fresh import`, async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { state: status, id: `preview-${status}` });
  await page.goto("/cockpit?v=user&share=share-remote");
  const local = page.getByRole("region", { name: "当前实例接收状态", exact: true });
  await expect(local.getByRole("alert")).toContainText(status === "unconfirmed" ? "可能已经发生更改" : "只完成了部分更改");
  await expect(page.getByText("正在读取本实例原预览", { exact: false })).toHaveCount(0);
  if (status === "partial") await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toHaveCount(0);
  else {
    await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "明确复制到另一项目…" })).toHaveCount(0);
  }
  expect(state.writes).toEqual([]);
});

test("an expired unapplied preview can only be renewed against its original target rather than silently selecting a new clone", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { state: "downloaded", id: "expired-ready", target: "original-target", expired: true });
  await page.goto("/cockpit?v=user&share=share-remote");
  await page.getByRole("button", { name: "关闭预览", exact: true }).click();
  await page.getByRole("button", { name: "重新预览原目标（不新复制）" }).click();
  await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toBeEnabled();
  expect(state.writes).toEqual([{ path: "/import/preview", body: { share_id: "share-remote", target_slug: "original-target" } }]);
});

test("five declared expert packages support multiword and specialized harness queries without claiming model certification", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  await page.goto("/cockpit?v=team&team_view=market");
  const entries = page.getByRole("navigation", { name: "精选专家", exact: true });
  await expect(entries.getByRole("button")).toHaveCount(5);
  await expect(page.getByText("兼容性来自包的声明", { exact: false })).toBeVisible();
  await page.getByRole("searchbox", { name: "场景与方法" }).fill("Codex 执行");
  await page.getByLabel("兼容 harness（声明）", { exact: true }).fill("codex");
  await page.getByRole("button", { name: "查询目录" }).click();
  await expect(entries.getByRole("button")).toHaveCount(1);
  await expect(entries).toContainText("Codex 执行专家");
  await page.getByLabel("兼容 harness（声明）", { exact: true }).fill("claude-code");
  await page.getByRole("button", { name: "查询目录" }).click();
  await expect(entries.getByRole("button")).toHaveCount(0);
  await page.getByRole("searchbox", { name: "场景与方法" }).fill("Claude 研究");
  await page.getByRole("button", { name: "查询目录" }).click();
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
