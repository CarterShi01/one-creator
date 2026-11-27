import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "./fixtures";
import { mockSharingApi } from "./sharing-fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("private Web deep links enter light sharing, edit a local attachment offline from official configuration and never load desktop surfaces", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  const modules: string[] = [];
  page.on("request", (request) => modules.push(decodeURIComponent(request.url())));
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local&draft_path=notes%2Fmethod.md");
  await expect(page).toHaveURL(/\/m\/user\?view=sent&draft=draft-local&draft_path=/);
  const file = page.getByRole("region", { name: "草稿附件文件", exact: true });
  await expect(file).toContainText("Original draft method.");
  await file.getByRole("button", { name: "编辑此草稿文本" }).click();
  await file.getByRole("textbox", { name: "草稿附件文本" }).fill("An edited private draft attachment.");
  await file.getByRole("button", { name: "保存到草稿附件", exact: true }).click();
  await expect(page).not.toHaveURL(/draft_path=/);
  await expect(page.getByText("不能发送：", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "核对上传版本…" })).toBeDisabled();
  expect(state.writes.map((write) => write.path)).toEqual(["/drafts/file"]);
  expect(modules.filter((url) => /workspace\/src\/(?:surfaces|floorplans)\//.test(url) || /cytoscape/.test(url))).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("private Web preserves heavy links for desktop and retired mobile governance never submits decisions", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (!["GET", "HEAD"].includes(request.method())) writes.push(new URL(request.url()).pathname); });
  await page.goto("/cockpit?v=projects&project_view=types&type_key=goal");
  await expect(page).toHaveURL(/\/m\/desktop\?/);
  await expect(page.getByRole("heading", { name: "请在桌面客户端继续" })).toBeVisible();
  await expect(page.getByText("/cockpit?v=projects&project_view=types&type_key=goal", { exact: true })).toBeVisible();
  await page.goto("/m/review?kind=team");
  await expect(page.getByRole("heading", { name: "请在桌面客户端继续" })).toBeVisible();
  await expect(page.getByText("/m/review?kind=team", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /批准|Accept|加入团队/ })).toHaveCount(0);
  expect(writes.filter((path) => /draft-decision|reconciliation\/decision|project-knowledge\/decision/.test(path))).toEqual([]);
});

test("partial Project import is reported with paused target and written files rather than a blanket success", async ({ page }) => {
  const state = await mockSharingApi(page);
  state.importStatus = "partial";
  await page.goto("/m/user?view=inbox&share=share-remote");
  await page.getByRole("button", { name: "下载到本实例并预览" }).click();
  await expect(page.getByRole("heading", { name: "导入预览 · 新项目" })).toBeVisible();
  await page.getByRole("button", { name: "确认按此预览导入新项目" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "只完成了部分导入" })).toBeVisible();
  await expect(page.getByText("notes/shared.md", { exact: true }).last()).toBeVisible();
  expect(state.writes.map((write) => write.path)).toEqual(["/import/preview", "/import/commit"]);
});

test("official share handoff keeps the target instance, previews only and provides an exact client continuation", async ({ page }) => {
  const share = `share_${"x".repeat(24)}`, shareUrl = `https://official.example.test/share/${share}`;
  const state = await mockSharingApi(page, { shareId: share, shareUrl });
  await page.goto(`/cockpit?${new URLSearchParams({ v: "user", share, share_intent: "import", share_instance: state.instanceId })}`);
  await expect(page).toHaveURL(/\/m\/user\?.*share_intent=import.*share_instance=local-instance/);
  await expect(page.getByRole("region", { name: "导入预览", exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "官方分享链接", exact: true })).toHaveValue(shareUrl);
  const continuation = new URL((await page.getByRole("link", { name: "在客户端继续这份分享", exact: true }).getAttribute("href"))!);
  expect(continuation.hostname).toBe("import-share");
  expect(continuation.searchParams.get("share")).toBe(share);
  expect(continuation.searchParams.get("instance")).toBe(state.instanceId);
  expect(state.writes.map((write) => write.path)).toEqual(["/import/preview"]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("an official handoff to a different OC cannot read or preview a share on this instance", async ({ page }) => {
  const state = await mockSharingApi(page);
  await page.goto("/cockpit?v=user&share=share-remote&share_intent=import&share_instance=another-instance");
  await expect(page.getByRole("alert").filter({ hasText: "当前实例不是链接所选目标" })).toBeVisible();
  expect(state.writes).toEqual([]);
  expect(state.reads.some((read) => read.startsWith("/item"))).toBe(false);
});
