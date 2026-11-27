import { expect, test } from "@playwright/test";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "../../web/ui-contract/fixtures";
import { mockSharingApi } from "../../web/ui-contract/sharing-fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("accepted share with a failed private receipt is frozen for verification, never resent or replaced by a new draft", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.sendCommittedFailure = true;
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  await page.getByRole("button", { name: "核对并发送…", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "核对这次上传与发送" });
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "亲自确认发送这一版" }).click();
  const changed = page.getByRole("alert", { name: "更改已经发生", exact: true });
  await expect(changed).toContainText("官方中心已接受");
  await expect(changed).toContainText("share-accepted");
  await expect(changed).toContainText("accepted-intent");
  await expect(page.getByRole("strong").filter({ hasText: "中心已接受，回执待核对" })).toBeVisible();
  await expect(changed).not.toContainText(/未发送|未导入/);
  await expect(page.getByRole("button", { name: "核对并重试同一发送意图", exact: true })).toBeDisabled();
  await expect(page.getByRole("textbox", { name: "正文", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "更新附件到最新", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "重新读取服务器版本" }).click();
  await expect(changed).toBeVisible();
  expect(state.writes.map((write) => write.path)).toEqual(["/drafts/send"]);
  await changed.getByRole("button", { name: "核对既有发送记录" }).click();
  await expect(page).toHaveURL(/user_view=sent&share=share-accepted$/);
  expect(state.writes.map((write) => write.path)).toEqual(["/drafts/send"]);
});

test("a later authoritative receipt clears the committed warning only for the same share and intent", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.sendCommittedFailure = true;
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  await page.getByRole("button", { name: "核对并发送…", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "核对这次上传与发送" });
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "亲自确认发送这一版" }).click();
  await expect(page.getByRole("alert", { name: "更改已经发生" })).toBeVisible();
  state.draft = { ...state.draft, status: "sent", share_id: "another-share", send_intent_id: "another-intent", revision: state.draft.revision + 1 };
  await page.getByRole("button", { name: "重新读取服务器版本" }).click();
  await expect(page.getByRole("alert", { name: "更改已经发生" })).toBeVisible();
  state.draft = { ...state.draft, status: "sent", share_id: "share-accepted", send_intent_id: "accepted-intent", revision: state.draft.revision + 1 };
  await page.getByRole("button", { name: "重新读取服务器版本" }).click();
  await expect(page.getByText("已核对同一 share_id / intent_id 的发送回执。", { exact: true })).toBeVisible();
  await expect(page.getByRole("alert", { name: "更改已经发生", exact: true })).toHaveCount(0);
  expect(state.writes.filter((write) => write.path === "/drafts/send")).toHaveLength(1);
});

test("Project postcommit receipt failure reports the existing target and prevents another preview or commit", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.importCommittedFailure = true;
  state.importStatus = "partial";
  await page.goto("/cockpit?v=user&share=share-remote");
  await page.getByRole("button", { name: "下载并预览导入" }).click();
  await page.getByRole("button", { name: "按此预览导入新项目" }).click();
  const changed = page.getByRole("alert", { name: "更改已经发生", exact: true });
  await expect(changed).toContainText("project://friend-shared");
  await expect(changed).toContainText("notes/shared.md");
  await expect(changed).toContainText("仅部分更改已发生");
  await expect(changed).not.toContainText(/未发送|未导入/);
  await expect(page.getByRole("button", { name: "按此预览导入新项目" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "查看本地预览 / 既有回执" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "明确复制到另一项目…" })).toHaveCount(0);
  expect(state.writes.map((write) => write.path)).toEqual(["/import/preview", "/import/commit"]);
  await changed.getByRole("button", { name: "核对既有导入目标" }).click();
  await expect(page).toHaveURL(/v=projects&obj=project%3Afriend-shared$/);
});

test("accepted Team publication retries only the identical preview and digest after an explicit click", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  state.publicationPending = 1;
  await page.goto("/cockpit?v=team&team_view=market&entry_id=oc-project-coach");
  await page.getByRole("button", { name: "预览兼容、文件与加入路径" }).click();
  await page.getByRole("button", { name: "按此预览加入团队" }).click();
  const changed = page.getByRole("alert", { name: "更改已经发生", exact: true });
  await expect(changed).toContainText("团队定义已接受");
  await expect(changed).toContainText("热发布尚未完成");
  await expect(changed).toContainText("preview-1");
  await expect(changed).toContainText("e".repeat(64));
  await expect(page.getByRole("button", { name: "按此预览加入团队" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "预览兼容、文件与加入路径" })).toBeDisabled();
  expect(state.writes.map((write) => write.path)).toEqual(["/catalog/preview", "/import/commit"]);
  await page.getByRole("button", { name: "仅重试此预览的热发布" }).click();
  await expect(page.getByRole("heading", { name: "服务器回执：imported" })).toBeVisible();
  expect(state.writes.filter((write) => write.path === "/import/commit").map((write) => write.body)).toEqual([
    { preview_id: "preview-1", expected_digest: "e".repeat(64) },
    { preview_id: "preview-1", expected_digest: "e".repeat(64) },
  ]);
  expect(state.writes.filter((write) => write.path === "/catalog/preview")).toHaveLength(1);
});

test("a 410 during the allowed publication retry preserves accepted state and stops further retries", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.publicationPending = 1;
  await page.goto("/cockpit?v=team&team_view=market&entry_id=oc-project-coach");
  await page.getByRole("button", { name: "预览兼容、文件与加入路径" }).click();
  await page.getByRole("button", { name: "按此预览加入团队" }).click();
  await expect(page.getByRole("alert", { name: "更改已经发生" })).toBeVisible();
  let retries = 0;
  await page.route("**/v1/account/sharing/import/commit", (route) => {
    retries++; return route.fulfill({ status: 410, json: { error: "preview_expired_authoritatively" } });
  });
  await page.getByRole("button", { name: "仅重试此预览的热发布" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "HTTP 410" })).toBeVisible();
  await expect(page.getByRole("alert", { name: "更改已经发生" })).toContainText("团队定义已接受");
  await expect(page.getByRole("button", { name: "仅重试此预览的热发布" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "按此预览加入团队" })).toHaveCount(0);
  expect(retries).toBe(1);
});

test("unknown sends continue with the same draft and existing intent, without preparing a replacement", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.draft = { ...state.draft, status: "unknown", send_intent_id: "original-intent" };
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  await page.getByRole("button", { name: "核对并重试同一发送意图" }).click();
  const dialog = page.getByRole("dialog", { name: "核对这次上传与发送" });
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "亲自确认发送这一版" }).click();
  await expect(page.getByRole("strong").filter({ hasText: "已发送" })).toBeVisible();
  expect(state.writes.map((write) => write.path)).toEqual(["/drafts/send"]);
  expect(state.draft.send_intent_id).toBe("original-intent");
  expect(state.writes[0]!.body.draft_id).toBe("draft-local");
});

test("download package review uses the platform save port and never writes source data or sends", async ({ page }) => {
  const state = await mockSharingApi(page);
  const bytes = Buffer.from([0x50, 0x4b, 0x05, 0x06, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
  state.draft = { ...state.draft, attachments: state.draft.attachments.map((attachment) => ({
    ...attachment, digest: createHash("sha256").update(bytes).digest("hex"), size: bytes.length,
  })) };
  const downloads: string[] = [];
  await page.route("**/v1/account/sharing/draft-package?*", (route) => {
    downloads.push(route.request().method());
    return route.fulfill({ body: bytes, headers: { "content-type": "application/zip", "cache-control": "no-store",
      "content-disposition": 'attachment; filename="server-safe.zip"' } });
  });
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  const runtime = `/@fs/${fileURLToPath(new URL("../../workspace/src/platform/runtime.ts", import.meta.url)).replaceAll("\\", "/")}`;
  await page.evaluate(async (url) => {
    const { getPlatformBridge } = await import(url);
    Object.assign(getPlatformBridge(), { saveFile: async (input: { suggestedName: string; type: string; bytes: Uint8Array }) => {
      Object.assign(window, { savedDraftPackage: { name: input.suggestedName, type: input.type, bytes: Array.from(input.bytes) } }); return true;
    } });
  }, runtime);
  await page.getByRole("button", { name: "下载附件包复核", exact: true }).click();
  await expect(page.getByText("附件包已交给保存，并核对当前 revision / SHA256", { exact: false })).toBeVisible();
  expect(await page.evaluate(() => (window as Window & { savedDraftPackage?: unknown }).savedDraftPackage)).toEqual({
    name: "oc-share-draft.zip", type: "application/zip", bytes: Array.from(bytes),
  });
  expect(downloads).toEqual(["GET"]);
  expect(state.writes).toEqual([]);
});
