import { expect, test, type Page } from "@playwright/test";
import axe from "axe-core";
import {
  mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi,
} from "./fixtures";
import { mockSharingApi, seedLocalShareReceipt } from "./sharing-fixtures";

async function seriousViolations(page: Page) {
  await page.addScriptTag({ content: axe.source });
  return page.evaluate(async () => {
    const runner = (window as unknown as {
      axe: { run: () => Promise<{ violations: { id: string; impact: string | null; nodes: { target: string[] }[] }[] }> };
    }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious")
      .map((item) => ({ id: item.id, nodes: item.nodes.slice(0, 3).map((node) => node.target.join(" ")) }));
  });
}

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
  await mockSharingApi(page);
  await page.route("**/v1/account/hands", (route) => route.fulfill({ json: { ok: true, hands: [] } }));
  await page.route("**/v1/account/device-authorizations/ABCD-EFGH", (route) => route.fulfill({ json: {
    ok: true, user_code: "ABCD-EFGH", agent: "pi", machine_ref: "machine://singapore-2",
    machine_label: "Singapore 2", expires_at: "2099-12-01T00:00:00Z", state: "pending",
  } }));
});

for (const viewport of [
  { name: "private browser", width: 1440, height: 960 },
  { name: "phone", width: 390, height: 844 },
]) {
  for (const scenario of [
    { name: "pending items", path: "/", ready: "决定是否调整动态规划训练配比" },
    { name: "light Project list", path: "/cockpit?v=projects", ready: "algorithm_practice" },
    { name: "light Project material", path: "/cockpit?v=projects&obj=project%3Aalgorithm_practice", ready: "建立可复盘的算法训练闭环。" },
    { name: "work question and evidence", path: "/cockpit?v=work&work_view=dag&task=305", ready: "先复盘哪一道题？" },
    { name: "bounded completed results", path: "/m/work?view=results", ready: "工作结果" },
    { name: "sharing inbox", path: "/m/user?view=inbox", ready: "来自朋友的项目" },
    { name: "draft attachment preview", path: "/m/user?view=sent&draft=draft-local&draft_path=notes%2Fmethod.md", ready: "Original draft method." },
    { name: "Account identity", path: "/m/user?view=account", ready: "builder@example.com" },
    { name: "Account bindings", path: "/m/user?view=bindings", ready: "设备与应用授权" },
    { name: "heavy workspace handoff", path: "/cockpit?v=team&team_view=market", ready: "请在桌面客户端继续" },
    { name: "machine authorization", path: "/link?request=ABCD-EFGH", ready: "允许连接这台机器？" },
  ]) {
    test(`${viewport.name} ${scenario.name} has no critical or serious axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.goto(scenario.path);
      await expect(page.getByText(scenario.ready, { exact: true }).filter({ visible: true }).first()).toBeVisible();
      expect(await seriousViolations(page)).toEqual([]);
    });
  }
}

test("phone stop confirmation remains an explicit accessible control intent", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m/work?task=305");
  await page.getByRole("button", { name: "停止", exact: true }).click();
  await expect(page.getByRole("heading", { name: "停止这次执行？" })).toBeVisible();
  expect(await seriousViolations(page)).toEqual([]);
});

test("phone attachment editing and final Send consent are both accessible without native or governance controls", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m/user?view=sent&draft=draft-local&draft_path=notes%2Fmethod.md");
  const file = page.getByRole("region", { name: "草稿附件文件", exact: true });
  await file.getByRole("button", { name: "编辑此草稿文本" }).click();
  await file.getByRole("textbox", { name: "草稿附件文本" }).fill("Only an unsent local snapshot edit.");
  expect(await seriousViolations(page)).toEqual([]);
  await file.getByRole("button", { name: "放弃文件修改", exact: true }).click();
  await file.getByRole("button", { name: "关闭附件预览" }).click();
  await page.getByRole("button", { name: "核对上传版本…" }).click();
  await expect(page.getByRole("region", { name: "发送前核对", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "亲自确认发送这一版" })).toBeDisabled();
  expect(await seriousViolations(page)).toEqual([]);
});

test("phone applied local receipt and explicit-copy form remain accessible without another import", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { target: "existing-project", expired: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m/user?view=inbox&share=share-remote");
  await expect(page.getByRole("heading", { name: "本实例导入回执", exact: true })).toBeVisible();
  expect(await seriousViolations(page)).toEqual([]);
  await page.getByRole("button", { name: "明确复制到另一项目…" }).click();
  await page.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("another-project");
  expect(await seriousViolations(page)).toEqual([]);
  expect(state.writes).toEqual([]);
});

for (const state of ["unconfirmed", "partial"] as const) test(`phone ${state} local verification state has no critical or serious axe violations`, async ({ page }) => {
  const api = await mockSharingApi(page);
  seedLocalShareReceipt(api, { state });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m/user?view=inbox&share=share-remote");
  await expect(page.getByRole("region", { name: "当前实例接收状态", exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "导入预览", exact: true })).toBeVisible();
  expect(await seriousViolations(page)).toEqual([]);
});
