import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "./fixtures";
import { mockSharingApi, seedLocalShareReceipt } from "./sharing-fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("phone refresh restores instance A's existing Project while the same share in instance B remains undownloaded", async ({ page, browser }) => {
  const a = await mockSharingApi(page);
  a.instanceId = "instance-a";
  await page.goto("/m/user?view=inbox&share=share-remote");
  await page.getByRole("button", { name: "下载到本实例并预览" }).click();
  await page.getByRole("button", { name: "确认按此预览导入新项目" }).click();
  await expect(page.getByRole("heading", { name: "当前实例：已导入本实例" })).toBeVisible();
  const writes = a.writes.length;
  await page.reload();
  await expect(page.getByRole("heading", { name: "本实例导入回执", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "确认按此预览导入新项目" })).toHaveCount(0);
  expect(a.writes).toHaveLength(writes);
  expect(a.reads.some((path) => path.startsWith("/import/preview?id="))).toBe(true);
  await page.getByRole("button", { name: "打开本实例项目", exact: true }).click();
  await expect(page).toHaveURL(/\/m\/library\?project=friend-shared$/);

  const other = await browser.newPage({ viewport: { width: 390, height: 844 } });
  try {
    await mockProbeApi(other);
    const b = await mockSharingApi(other); b.instanceId = "instance-b";
    await other.goto("/m/user?view=inbox");
    await expect(other.getByText("本实例 instance-b：尚未下载", { exact: true })).toBeVisible();
    await other.getByRole("button", { name: "阅读分享" }).click();
    await expect(other.getByRole("heading", { name: "当前实例：尚未下载", exact: true })).toBeVisible();
    await expect(other.getByRole("button", { name: "打开本实例项目" })).toHaveCount(0);
    await expect(other.getByRole("button", { name: "下载到本实例并预览" })).toBeEnabled();
    expect(b.writes).toEqual([]);
    expect(b.reads.filter((path) => path.startsWith("/import/preview?id="))).toEqual([]);
  } finally { await other.close(); }
});

for (const status of ["unconfirmed", "partial"] as const) test(`phone ${status} state restores a read-only local preview and preserves the verification warning`, async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { state: status, id: `preview-${status}` });
  await page.goto("/m/user?view=inbox&share=share-remote");
  const local = page.getByRole("region", { name: "当前实例接收状态", exact: true });
  await expect(local.getByRole("alert")).toContainText(status === "partial" ? "只完成了部分更改" : "可能已经发生更改");
  if (status === "partial") await expect(page.getByRole("button", { name: "确认按此预览导入新项目" })).toHaveCount(0);
  else {
    await expect(page.getByRole("button", { name: "确认按此预览导入新项目" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "明确复制到另一项目…" })).toHaveCount(0);
  }
  expect(state.writes).toEqual([]);
});

test("phone new-copy flow requires a different target and keeps the original applied receipt intact", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state, { id: "original-copy", target: "original-project" });
  await page.goto("/m/user?view=inbox&share=share-remote");
  await expect(page.getByRole("heading", { name: "本实例导入回执", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "明确复制到另一项目…" }).click();
  const copy = page.getByRole("region", { name: "明确新复制", exact: true });
  await copy.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("original-project");
  await expect(copy.getByRole("button", { name: "预览另一份项目复制" })).toBeDisabled();
  await copy.getByRole("textbox", { name: "另一份项目的目标标识" }).fill("another-project");
  await copy.getByRole("button", { name: "预览另一份项目复制" }).click();
  await page.getByRole("button", { name: "确认按此预览导入新项目" }).click();
  await expect(page.getByRole("heading", { name: "当前实例：已导入本实例", exact: true })).toBeVisible();
  expect(state.writes[0]).toEqual({ path: "/import/preview", body: { share_id: "share-remote", target_slug: "another-project" } });
  expect(state.local.result?.project_ref).toBe("project://another-project");
  expect(state.previews.get("original-copy")?.result?.project_ref).toBe("project://original-project");
  expect(state.writes.filter((write) => write.path === "/import/commit")).toHaveLength(1);
});

test("local preview denial remains visible and does not fall back to redownloading or a new import", async ({ page }) => {
  const state = await mockSharingApi(page);
  seedLocalShareReceipt(state);
  await page.route("**/v1/account/sharing/import/preview?id=*", (route) => route.fulfill({ status: 403, json: { error: "local_preview_forbidden" } }));
  await page.goto("/m/user?view=inbox&share=share-remote");
  await expect(page.getByRole("alert").filter({ hasText: "HTTP 403：local_preview_forbidden" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "当前实例：已导入本实例", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "明确复制到另一项目…" })).toHaveCount(0);
  expect(state.writes).toEqual([]);
});
