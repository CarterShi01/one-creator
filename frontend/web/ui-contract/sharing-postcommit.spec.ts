import { expect, test } from "@playwright/test";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import axe from "axe-core";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "./fixtures";
import { mockSharingApi } from "./sharing-fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("phone accepted-send receipt failure keeps the known share and intent and offers verification instead of another send", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.sendCommittedFailure = true;
  await page.goto("/m/user?view=sent&draft=draft-local");
  await page.getByRole("button", { name: "核对上传版本…" }).click();
  const review = page.getByRole("region", { name: "发送前核对", exact: true });
  await review.getByRole("checkbox").check();
  await review.getByRole("button", { name: "亲自确认发送这一版" }).click();
  const changed = page.getByRole("alert", { name: "更改已经发生", exact: true });
  await expect(changed).toContainText("官方中心已接受");
  await expect(changed).toContainText("share-accepted");
  await expect(changed).toContainText("accepted-intent");
  await expect(page.getByRole("heading", { name: /中心已接受，回执待核对/ })).toBeVisible();
  await expect(changed).not.toContainText(/未发送|未导入/);
  await expect(page.getByRole("button", { name: "核对上传版本…" })).toBeDisabled();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const runner = (window as unknown as { axe: { run: () => Promise<{ violations: { id: string; impact: string }[] }> } }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious").map((item) => item.id);
  });
  expect(violations).toEqual([]);
  expect(state.writes.map((write) => write.path)).toEqual(["/drafts/send"]);
  await changed.getByRole("button", { name: "核对既有发送记录" }).click();
  await expect(page).toHaveURL(/view=sent&share=share-accepted$/);
});

test("phone Project postcommit receipt failure shows applied target and blocks a replacement import", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.importCommittedFailure = true;
  await page.goto("/m/user?view=inbox&share=share-remote");
  await page.getByRole("button", { name: "下载到本实例并预览" }).click();
  await page.getByRole("button", { name: "确认按此预览导入新项目" }).click();
  const changed = page.getByRole("alert", { name: "更改已经发生", exact: true });
  await expect(changed).toContainText("project://friend-shared");
  await expect(changed).toContainText("notes/shared.md");
  await expect(changed).not.toContainText(/未发送|未导入/);
  await expect(page.getByRole("button", { name: "确认按此预览导入新项目" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "查看本地预览 / 既有回执" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "明确复制到另一项目…" })).toHaveCount(0);
  expect(state.writes.map((write) => write.path)).toEqual(["/import/preview", "/import/commit"]);
  await changed.getByRole("button", { name: "核对既有导入目标" }).click();
  await expect(page).toHaveURL(/\/m\/library\?project=friend-shared$/);
});

for (const status of [403, 404, 410]) test(`phone mailbox preserves authoritative HTTP ${status} instead of showing an empty inbox`, async ({ page }) => {
  await mockSharingApi(page);
  await page.route("**/v1/account/sharing/mailbox?*", (route) => route.fulfill({ status, json: { error: `authoritative_${status}` } }));
  await page.goto("/m/user?view=inbox");
  await expect(page.getByRole("alert").filter({ hasText: `HTTP ${status}：authoritative_${status}` })).toBeVisible();
  await expect(page.getByText("当前没有分享记录。", { exact: true })).toHaveCount(0);
});

test("explicit disabled sharing remains normal online state with local drafts available", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  const mailbox: string[] = [];
  page.on("request", (request) => { if (new URL(request.url()).pathname === "/v1/account/sharing/mailbox") mailbox.push(request.url()); });
  await page.goto("/m/user?view=sent");
  await expect(page.getByRole("heading", { name: "分享训练方法" })).toBeVisible();
  await expect(page.getByText("发送不可用：", { exact: false })).toBeVisible();
  await expect(page.getByText("当前离线", { exact: true })).toHaveCount(0);
  expect(mailbox).toEqual([]);
  expect(state.writes).toEqual([]);
});

test("phone downloads the immutable draft package through the shared save helper without an upload or source mutation", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  const bytes = Buffer.from([0x50, 0x4b, 0x05, 0x06, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
  state.draft = { ...state.draft, attachments: state.draft.attachments.map((attachment) => ({
    ...attachment, digest: createHash("sha256").update(bytes).digest("hex"), size: bytes.length,
  })) };
  await page.route("**/v1/account/sharing/draft-package?*", (route) => route.fulfill({ body: bytes,
    headers: { "content-type": "application/zip", "cache-control": "no-store" } }));
  await page.goto("/m/user?view=sent&draft=draft-local");
  const runtime = `/@fs/${fileURLToPath(new URL("../../workspace/src/platform/runtime.ts", import.meta.url)).replaceAll("\\", "/")}`;
  await page.evaluate(async (url) => {
    const { getPlatformBridge } = await import(url);
    Object.assign(getPlatformBridge(), { saveFile: async (input: { suggestedName: string; bytes: Uint8Array }) => {
      Object.assign(window, { savedDraftPackage: { name: input.suggestedName, bytes: Array.from(input.bytes) } }); return true;
    } });
  }, runtime);
  await page.getByRole("button", { name: "下载附件包复核", exact: true }).click();
  await expect(page.getByText("附件包已交给保存，并核对当前 revision / SHA256", { exact: false })).toBeVisible();
  expect(await page.evaluate(() => (window as Window & { savedDraftPackage?: unknown }).savedDraftPackage)).toEqual({
    name: "oc-share-draft.zip", bytes: Array.from(bytes),
  });
  expect(state.writes).toEqual([]);
});
