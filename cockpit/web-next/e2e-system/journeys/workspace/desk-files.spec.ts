import { expect, test, type Locator, type Page } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

async function refreshDeskUntilVisible(page: Page, target: Locator): Promise<void> {
  await expect.poll(async () => {
    if (await target.isVisible().catch(() => false)) return true;
    const refresh = page.getByRole("button", { name: /^(刷新|重新检查)$/ });
    if (await refresh.isVisible().catch(() => false)) await refresh.click().catch(() => undefined);
    return false;
  }, {
    timeout: 120_000,
    intervals: [1_000, 2_000, 5_000, 10_000],
    message: "通过页面可见的刷新操作恢复 Desk 只读列表",
  }).toBe(true);
}

test("J08 Persona 在个人 Desk 完成目录、文件、移动、回收与恢复闭环", journey({
  id: "J08", area: "workspace", risk: "high", cases: ["C070", "C071", "C072", "C073", "C074"], smoke: true, modes: ["contract", "full"], evidence: "deployed",
}), async ({ page }, testInfo) => {
  test.setTimeout(mode === "full" ? 600_000 : 240_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const suffix = mode === "full" ? Date.now().toString(36) : "contract";
  const directory = `e2e-review-${suffix}`;
  const sourceName = `founder-note-${suffix}.txt`;
  const movedName = `founder-note-moved-${suffix}.txt`;
  const sourcePath = `${directory}/${sourceName}`;
  const content = "Cockpit Next Desk system journey: visible upload and durable authority.";
  observeTransport(page, transport);

  try {
    await test.step("C070 从可见控件创建隔离目录", async () => {
      await enter(page, "/?v=memory", "资料库");
      await page.getByRole("button", { name: "新建目录" }).click();
      await page.getByLabel("新目录名").fill(directory);
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/mkdir", { timeout: 60_000 });
      await page.getByRole("button", { name: "创建", exact: true }).click();
      expect((await created).status()).toBe(200);
      await expect(page.getByRole("button", { name: new RegExp(directory) }).first()).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C070", step: "directory-created", visible: "新目录出现在个人 Desk 根目录",
        authority: { path: directory, kind: "directory" }, founder_review: "目录创建入口、命名和反馈是否自然",
      });
    });

    await test.step("C071 上传文件并按需读取正文", async () => {
      await page.getByRole("button", { name: new RegExp(directory) }).first().click();
      await expect(page).toHaveURL(new RegExp(`desk_path=${encodeURIComponent(directory)}`));
      await expect(page.getByRole("navigation", { name: "资料库路径" })
        .getByRole("button", { name: directory, exact: true })).toBeVisible();
      const uploaded = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/write", { timeout: 60_000 });
      await page.locator('input[type="file"]').setInputFiles({ name: sourceName, mimeType: "text/plain", buffer: Buffer.from(content) });
      expect((await uploaded).status()).toBe(200);
      await expect(page.getByRole("button", { name: new RegExp(sourceName) }).first()).toBeVisible();
      await page.getByRole("button", { name: new RegExp(sourceName) }).first().click();
      await expect(page.locator(".oc-m6-file-reader pre")).toContainText(content);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C071", step: "file-readable", visible: "上传文件可从目录打开并读取原始正文",
        authority: { path: sourcePath, content_length: content.length }, founder_review: "上传后找到文件和阅读正文是否顺手",
      });
    });

    await test.step("C072 使用页面拿到的当前 etag 移动文件", async () => {
      const moved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/move", { timeout: 60_000 });
      await page.getByLabel("移动 / 归档到").fill(movedName);
      await page.getByRole("button", { name: "移动", exact: true }).click();
      expect((await moved).status()).toBe(200);
      await expect(page).toHaveURL(new RegExp(`desk_path=${encodeURIComponent(movedName)}`));
      await expect(page.locator(".oc-m6-file-reader pre")).toContainText(content);
      await page.reload({ waitUntil: "domcontentloaded", timeout: 30_000 });
      await expect(page.locator(".oc-m6-file-reader pre")).toContainText(content);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C072", step: "moved-and-reloaded", visible: "移动后的新路径在刷新后仍读取同一正文",
        authority: { old_path: sourcePath, path: movedName }, founder_review: "移动语义和目标路径反馈是否清楚",
      });
    });

    await test.step("C073 回收后凭本次收据恢复，C074 再刷新确认持久化", async () => {
      // The move target is the Desk root, so the reader's parent is already the
      // root and deliberately has no redundant "back" button.
      await page.getByRole("button", { name: "资料库", exact: true }).click();
      const trashed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/trash", { timeout: 60_000 });
      await page.getByRole("button", { name: `回收 ${movedName}` }).click();
      expect((await trashed).status()).toBe(200);
      const undo = page.getByText("本次会话可撤销");
      await expect(undo).toBeVisible();
      await expect(undo).toBeInViewport();
      await expect(page.getByRole("button", { name: "恢复", exact: true })).toBeInViewport();
      await expect(page.getByRole("button", { name: new RegExp(movedName) })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C073", step: "trashed-with-visible-receipt", visible: "文件从列表消失，页面显示本次会话可用的恢复入口",
        authority: { path: movedName, trashed: true }, founder_review: "回收反馈与恢复入口是否足够明确，能否避免误删焦虑",
      });
      const restored = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/restore", { timeout: 60_000 });
      await page.getByRole("button", { name: "恢复", exact: true }).click();
      expect((await restored).status()).toBe(200);
      const restoredFile = page.getByRole("button", { name: new RegExp(movedName) }).first();
      await expect(restoredFile).toBeVisible();
      await page.reload({ waitUntil: "domcontentloaded", timeout: 30_000 });
      await refreshDeskUntilVisible(page, restoredFile);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C074", step: "restored-and-persisted", visible: "文件回收、撤销恢复并刷新后仍存在",
        authority: { path: movedName, restored: true }, founder_review: "误操作撤销是否足够可发现、可理解",
      });
    });

    await test.step("清理本 Journey 创建的 Desk 对象", async () => {
      const trashedFile = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/trash", { timeout: 60_000 });
      await page.getByRole("button", { name: `回收 ${movedName}` }).click();
      expect((await trashedFile).status()).toBe(200);
      await expect(page.getByRole("button", { name: new RegExp(movedName) })).toHaveCount(0);
      const directoryEntry = page.getByRole("button", { name: new RegExp(directory) }).first();
      await refreshDeskUntilVisible(page, directoryEntry);

      const trashedDirectory = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/desk/trash", { timeout: 60_000 });
      await page.getByRole("button", { name: `回收 ${directory}` }).click();
      expect((await trashedDirectory).status()).toBe(200);
      await expect(page.getByRole("button", { name: new RegExp(directory) })).toHaveCount(0);
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/api/desk/mkdir", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/desk/write", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/desk/move", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/desk/trash", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/desk/restore", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J08", mode, timeline, transport);
  }
});
