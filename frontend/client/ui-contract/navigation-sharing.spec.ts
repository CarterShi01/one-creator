import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "../../web/ui-contract/fixtures";
import { mockSharingApi } from "../../web/ui-contract/sharing-fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("draft file preview edits the same snapshot, rejects binary/partial text and sends only the newly reviewed version", async ({ page }) => {
  const state = await mockSharingApi(page);
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  await expect(page.getByRole("heading", { name: "算法训练的分享草稿" })).toBeVisible();
  await page.getByRole("button", { name: "核对并发送…", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "发送前核对" });
  await expect(dialog.getByRole("button", { name: "确认发送" })).toBeDisabled();
  expect(state.writes.filter((write) => write.path.endsWith("/send"))).toEqual([]);
  await dialog.getByRole("button", { name: "取消", exact: true }).click();

  await page.getByRole("button", { name: "查看 / 修改 notes/method.md", exact: true }).click();
  await expect(page).toHaveURL(/draft_path=notes%2Fmethod.md/);
  const file = page.getByRole("region", { name: "草稿附件文件预览与编辑" });
  await expect(file).toContainText("Original draft method.");
  await file.getByRole("button", { name: "编辑此草稿附件文本" }).click();
  await file.getByRole("textbox", { name: "草稿附件文本" }).fill("Only this draft snapshot was edited.");
  await expect(page.getByRole("button", { name: "核对并发送…", exact: true })).toBeDisabled();
  await file.getByRole("button", { name: "保存到同一份草稿附件" }).click();
  await expect(page).not.toHaveURL(/draft_path=/);
  await expect(page.getByText("附件里的这个文件已保存", { exact: false })).toBeVisible();
  expect(state.writes.find((write) => write.path === "/drafts/file")?.body).toEqual({
    draft_id: "draft-local", expected_revision: 3, path: "notes/method.md", body: "Only this draft snapshot was edited.",
  });

  await page.getByRole("button", { name: "查看 / 修改 resources/diagram.png", exact: true }).click();
  await expect(file).toContainText("二进制附件");
  await expect(file.getByRole("button", { name: "编辑此草稿附件文本" })).toHaveCount(0);
  await file.getByRole("button", { name: "关闭附件预览" }).click();
  await page.getByRole("button", { name: "查看 / 修改 resources/oversize.txt", exact: true }).click();
  await expect(file.getByRole("alert")).toContainText("不是完整内容");
  await expect(file.getByRole("button", { name: "编辑此草稿附件文本" })).toBeDisabled();
  await file.getByRole("button", { name: "关闭附件预览" }).click();

  await page.getByRole("button", { name: "核对并发送…", exact: true }).click();
  await expect(dialog).toContainText("第 4 版");
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "确认发送" }).click();
  await expect(page.getByRole("strong").filter({ hasText: "已发送" })).toBeVisible();
  expect(state.writes.filter((write) => write.path === "/drafts/send").map((write) => write.body)).toEqual([{
    draft_id: "draft-local", expected_revision: 4, confirmed_digest: "4".repeat(64), expires_in_days: 7,
  }]);
});

test("a concurrent Agent revision never replaces unsubmitted fields or gets borrowed to overwrite its changes", async ({ page }) => {
  const state = await mockSharingApi(page);
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  await page.getByRole("textbox", { name: "正文", exact: true }).fill("My unsaved human edit.");
  state.draft = { ...state.draft, revision: 4, body: "The Agent saved a newer explanation." };
  await page.getByRole("button", { name: "重新读取" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "你正在改的是第 3 版" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "正文", exact: true })).toHaveValue("My unsaved human edit.");
  await expect(page.getByRole("button", { name: "保存这一版草稿" })).toBeDisabled();
  expect(state.writes).toEqual([]);
  await page.getByRole("button", { name: "放弃未保存的修改" }).click();
  await expect(page.getByRole("textbox", { name: "正文", exact: true })).toHaveValue("The Agent saved a newer explanation.");
});

test("a confirmed send exposes the center's canonical share URL immediately without uploading a second time", async ({ page, context }) => {
  const state = await mockSharingApi(page);
  const shareId = `share_${"s".repeat(24)}`, url = `https://official.example.test/share/${shareId}`;
  const sentItem = {
    id: shareId, share_url: url, sender_account_id: "oc-owner", source_instance_id: state.instanceId,
    recipients: ["oc-friend"], subject: state.draft.subject, body: state.draft.body,
    package_digest: state.draft.attachments[0]!.digest, package_size: 600,
    created_at: "2026-11-27T00:00:00Z", expires_at: "2099-12-01T00:00:00Z", revoked_at: null,
    draft_id: state.draft.id, draft_revision: state.draft.revision, intent_id: "known-intent",
  };
  await page.route("**/v1/account/sharing/drafts/send", (route) => {
    state.writes.push({ path: "/drafts/send", body: route.request().postDataJSON() });
    state.draft = { ...state.draft, status: "sent", share_id: shareId, send_intent_id: sentItem.intent_id };
    return route.fulfill({ json: { draft: state.draft, item: sentItem } });
  });
  await page.route(`**/v1/account/sharing/item?share_id=${shareId}`, (route) => route.fulfill({ json: { item: sentItem } }));
  await page.goto("/cockpit?v=user&user_view=sent&draft=draft-local");
  await expect(page.getByRole("button", { name: "核对并发送…", exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "分享链接", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "核对并发送…", exact: true }).click();
  const review = page.getByRole("dialog", { name: "发送前核对" });
  await review.getByRole("checkbox").check();
  await review.getByRole("button", { name: "确认发送" }).click();
  await expect(page.getByRole("textbox", { name: "分享链接", exact: true })).toHaveValue(url);
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: new URL(page.url()).origin });
  await page.getByRole("button", { name: "复制分享链接", exact: true }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(url);
  expect(state.writes.filter((write) => write.path === "/drafts/send")).toHaveLength(1);
});

test("Project and Team sharing actions use the selected object and only create a local draft", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await page.getByRole("button", { name: "生成分享草稿", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "生成草稿" }).click();
  await expect(page).toHaveURL(/v=user&user_view=sent&draft=draft-local/);
  expect(state.writes[0]).toEqual({ path: "/drafts/create", body: { source_ref: "project://algorithm_practice" } });
  await page.goto("/cockpit?v=team&obj=role%3Aarchitect");
  await page.getByRole("button", { name: "生成分享草稿", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "生成草稿" }).click();
  await expect(page).toHaveURL(/v=user&user_view=sent&draft=draft-local/);
  expect(state.writes.at(-1)).toEqual({ path: "/drafts/create", body: { source_ref: "team/architect" } });
  expect(state.writes.filter((write) => write.path.endsWith("/send"))).toEqual([]);
});

test("Type management applies and removes one type through Project CAS while preserving other types", async ({ page }) => {
  const project = { slug: "algorithm_practice", title: "算法训练", revision: 5, status: "active", types: ["research"] };
  const writes: unknown[] = [];
  await page.route("**/v1/projects/types", (route) => route.fulfill({ json: { schema: "oc.project-types/1", projects: [project],
    entries: ["goal", "research"].map((key) => ({ key, title: key, description: "Existing accepted Team Role", role_ref: `team/${key}`,
      origin: "builtin", status: "resolved", usage: key === "goal" ? "builtin-type" : "in-use",
      graph_version: null, skills: ["review"], compatible_harnesses: ["codex"], projects: project.types.includes(key) ? [project] : [] })) } }));
  await page.route("**/v1/projects/update", (route) => {
    const body = route.request().postDataJSON(); writes.push(body);
    if (body.expected_revision !== project.revision) return route.fulfill({ status: 409, json: { detail: "Project revision conflict" } });
    project.types = body.types; project.revision++;
    return route.fulfill({ json: { ok: true, project } });
  });
  await page.goto("/cockpit?v=projects&project_view=types&type_key=goal");
  await page.getByRole("button", { name: "用到这个项目", exact: true }).click();
  await page.getByRole("dialog", { name: "确认项目类型变更" }).getByRole("button", { name: "确认修改" }).click();
  await expect(page.getByRole("button", { name: "从这个项目移除", exact: true })).toBeVisible();
  expect(writes[0]).toEqual({ slug: project.slug, expected_revision: 5, types: ["goal", "research"] });
  await page.getByRole("button", { name: "从这个项目移除", exact: true }).click();
  await page.getByRole("dialog", { name: "确认项目类型变更" }).getByRole("button", { name: "确认修改" }).click();
  expect(writes[1]).toEqual({ slug: project.slug, expected_revision: 6, types: ["research"] });
});

test("expert market previews a real import path and accepts only the confirmed package preview", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  await page.goto("/cockpit?v=team&team_view=market&entry_id=oc-project-coach");
  await expect(page.getByText("bundled-private-Team", { exact: false }).first()).toBeVisible();
  await page.getByRole("button", { name: "预览并加入…" }).click();
  await expect(page.getByRole("heading", { name: "加入团队前核对" })).toBeVisible();
  expect(state.writes.map((write) => write.path)).toEqual(["/catalog/preview"]);
  await page.getByRole("button", { name: "加入我的团队" }).click();
  await expect(page.getByRole("heading", { name: "结果：已导入" })).toBeVisible();
  expect(state.installed.has("oc-project-coach")).toBe(true);
  expect(state.writes.at(-1)?.body).toEqual({ preview_id: "preview-1", expected_digest: "e".repeat(64) });
});

test("User Center distinguishes private membership from official identity and revokes an actual device credential", async ({ page }) => {
  await mockSharingApi(page);
  let live = true;
  const revoked: string[] = [], automationMail: string[] = [];
  page.on("request", (request) => { if (new URL(request.url()).pathname === "/v1/automation/messages") automationMail.push(request.url()); });
  await page.route("**/v1/account/hands", (route) => route.fulfill({ json: { ok: true, hands: live ? [{
    label: "laptop", kind: "app_session", engine: "client", issued_at: "2026-11-26T01:00:00Z", expires_at: null, last_seen: null, revoked: false,
  }] : [] } }));
  await page.route("**/v1/account/credentials/app_session/laptop", (route) => {
    revoked.push(route.request().method()); live = false; return route.fulfill({ json: { ok: true } });
  });
  await page.goto("/cockpit?v=user&user_view=account");
  await expect(page.getByText("oc-owner", { exact: true })).toBeVisible();
  await expect(page.getByText("e2e", { exact: true })).toBeVisible();
  await page.getByRole("navigation", { name: "业务导航", exact: true }).getByRole("link", { name: "账号绑定", exact: true }).click();
  const row = page.locator(".oc-account-bindings").getByRole("listitem").filter({ hasText: "laptop" });
  await row.getByRole("button", { name: "撤销此授权" }).click();
  expect(revoked).toEqual([]);
  await page.getByRole("dialog", { name: "撤销此设备或应用的授权？" }).getByRole("button", { name: "确认撤销" }).click();
  await expect(row).toHaveCount(0);
  expect(revoked).toEqual(["DELETE"]);
  expect(automationMail).toEqual([]);
});

test("a draft remains discoverable when Account's authorization flow fences the create response", async ({ page }) => {
  const state = await mockSharingApi(page, { enabled: false });
  state.deleted = true;
  await page.route((url) => url.pathname === "/v1/actions", (route) => route.fulfill({ json: { actions: [{
    ref: "project/share-draft", module: "project", name: "share-draft", title: "生成分享草稿", kind: "direct", target: "project",
    sentence: "", command: "project.share-draft", group: "use", order: 35,
  }], count: 1 } }));
  const modules = {
    persistence: `/@fs/${fileURLToPath(new URL("../../workspace/src/query/persistence.ts", import.meta.url)).replaceAll("\\", "/")}`,
    client: `/@fs/${fileURLToPath(new URL("../../workspace/src/query/client.ts", import.meta.url)).replaceAll("\\", "/")}`,
  };
  let fenced = false;
  await page.route("**/v1/account/sharing/drafts/create", async (route) => {
    state.deleted = false;
    state.draft = { ...state.draft, revision: 1, subject: "授权刷新后仍可找到的草稿" };
    await page.evaluate(async ({ persistence, client }) => {
      const [{ invalidateClientIdentity }, { queryClient }] = await Promise.all([import(persistence), import(client)]);
      await invalidateClientIdentity(queryClient);
    }, modules);
    fenced = true;
    await route.fulfill({ json: { draft: state.draft } });
  });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await page.getByRole("button", { name: "生成分享草稿", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "生成草稿" }).click();
  await expect.poll(() => fenced).toBe(true);
  await expect(page).toHaveURL(/v=user&user_view=sent$/);
  await expect(page.getByRole("button", { name: /授权刷新后仍可找到的草稿/ })).toBeVisible();
});

test("only the sender can revoke a live share, after confirming, and the page then shows it revoked", async ({ page }) => {
  const state = await mockSharingApi(page);
  const shareId = `share_${"r".repeat(24)}`;
  let item = {
    id: shareId, share_url: `https://official.example.test/share/${shareId}`, sender_account_id: "oc-owner",
    source_instance_id: state.instanceId, recipients: ["oc-friend"], subject: "给朋友的项目", body: "请查收",
    package_digest: "d".repeat(64), package_size: 600, created_at: "2026-11-27T00:00:00Z",
    expires_at: "2099-12-01T00:00:00Z", revoked_at: null as string | null,
    draft_id: "draft-local", draft_revision: 3, intent_id: "known-intent",
  };
  await page.route(`**/v1/account/sharing/item?share_id=${shareId}`, (route) => route.fulfill({ json: { item } }));
  await page.route("**/v1/account/sharing/revoke", (route) => {
    state.writes.push({ path: "/revoke", body: route.request().postDataJSON() });
    item = { ...item, revoked_at: "2026-11-30T00:00:00Z" };
    return route.fulfill({ json: { item } });
  });
  await page.goto(`/cockpit?v=user&user_view=sent&share=${shareId}`);
  await page.getByRole("button", { name: "撤回这份分享", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "撤回这份分享？" });
  await expect(dialog).toContainText("oc-friend");
  expect(state.writes.filter((write) => write.path === "/revoke")).toHaveLength(0);
  await dialog.getByRole("button", { name: "确认撤回", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "已于 2026-11-30T00:00:00Z 撤回" })).toBeVisible();
  await expect(page.getByRole("button", { name: "撤回这份分享", exact: true })).toHaveCount(0);
  expect(state.writes.filter((write) => write.path === "/revoke")).toEqual([{ path: "/revoke", body: { share_id: shareId } }]);

  item = { ...item, revoked_at: null, sender_account_id: "oc-someone-else" };
  await page.goto(`/cockpit?v=user&share=${shareId}`);
  await expect(page.getByRole("heading", { name: "给朋友的项目" })).toBeVisible();
  await expect(page.getByRole("button", { name: "撤回这份分享", exact: true })).toHaveCount(0);
});
