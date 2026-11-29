import { expect, test, type Page } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { clickMutationWithIdentityRetry } from "../../support/mutation";
import { enter, mode, persona, reloadVerified } from "../../support/persona";

// One project page since round one: the 资料 folder of the project's content tree.
const resourceRoot = `/?v=projects&obj=project%3A${persona.project}&path=resources`;

function treeRow(page: Page, path: string) {
  return page.locator(`.oc-explorer [data-resource-path="${path}"]`);
}

/**
 * A ribbon command by name. In a narrow window a direct operation may sit in its
 * group's 更多 menu; open that menu first, the way a person would.
 */
function ribbon(page: Page, title: string) {
  const group = page.getByRole("toolbar", { name: "功能区" });
  const direct = group.getByRole("button", { name: title, exact: true });
  return {
    async click() {
      if (await direct.count()) { await direct.click(); return; }
      // Folded actions sit in a group's 更多 or in a collapsed group's flyout (spec 9.10).
      for (const opener of await group.locator(".oc-ribbon__group .oc-ribbon__more, .oc-ribbon__group button.oc-ribbon__group-button").all()) {
        await opener.click();
        const item = page.locator(".oc-ribbon-flyout").getByRole("button", { name: title, exact: true });
        if (await item.count()) { await item.click(); return; }
        await page.keyboard.press("Escape");
      }
      await direct.click();
    },
  };
}

const projectWrite = (operation: string) => (response: { request(): { method(): string; postDataJSON(): unknown }; url(): string }) =>
  response.request().method() === "POST"
  && new URL(response.url()).pathname === `/v1/project-resources/${operation}`
  && (response.request().postDataJSON() as { subject_ref?: string } | null)?.subject_ref === `project://${persona.project}`;

/** 回收 the open page or folder: the ribbon command, then the confirmation. */
async function trashSelected(page: Page) {
  return clickMutationWithIdentityRetry(
    page,
    (candidate) => projectWrite("trash")(candidate),
    async () => {
      await ribbon(page, "回收").click();
      await page.getByRole("alertdialog").getByRole("button", { name: "回收", exact: true }).click();
    },
  );
}

test("J08 项目资料完成目录、上传、移动、回收与从历史恢复闭环", journey({
  id: "J08", area: "workspace", risk: "high", cases: ["C070", "C071", "C072", "C073", "C074"], smoke: true, modes: ["contract", "full"], evidence: "deployed",
}), async ({ page }, testInfo) => {
  test.setTimeout(600_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const suffix = mode === "full" ? Date.now().toString(36) : "contract";
  const directory = `e2e-review-${suffix}`;
  const sourceName = `founder-note-${suffix}.txt`;
  const movedName = `founder-note-moved-${suffix}.txt`;
  const sourcePath = `resources/${directory}/${sourceName}`;
  const movedPath = `resources/${directory}/${movedName}`;
  const content = "Cockpit Next Project Resource journey: visible upload and durable authority.";
  observeTransport(page, transport);

  try {
    await test.step("C070 在项目的资料目录里新建目录", async () => {
      await enter(page, resourceRoot, /^内容 \/ 资料/);
      await page.getByRole("button", { name: "＋ 新建目录" }).click();
      await page.getByLabel("新目录名").fill(directory);
      const created = page.waitForResponse(projectWrite("mkdir"), { timeout: 60_000 });
      await page.getByRole("button", { name: "建立", exact: true }).click();
      expect((await created).status()).toBe(201);
      await expect(treeRow(page, `resources/${directory}`)).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C070", step: "project-resource-directory-created", visible: "新目录直接出现在项目内容目录的「资料」下",
        authority: { project: persona.project, path: `project://${persona.project}/context/resources/${directory}`, kind: "directory" }, founder_review: "目录建在哪里、属于哪个项目是否一眼可见",
      });
    });

    await test.step("C071 上传文件并按需读取正文", async () => {
      await treeRow(page, `resources/${directory}`).click();
      await expect(page).toHaveURL(new RegExp(`path=resources%2F${directory}`));
      await ribbon(page, "上传").click();
      await page.getByLabel("选择一个文件").setInputFiles({ name: sourceName, mimeType: "text/plain", buffer: Buffer.from(content) });
      const review = page.getByRole("dialog", { name: "确认导入文件" });
      await expect(review).toBeVisible();
      const uploaded = page.waitForResponse(projectWrite("upload"), { timeout: 60_000 });
      await review.getByRole("button", { name: "确认导入" }).click();
      expect((await uploaded).status()).toBe(200);
      await expect(treeRow(page, sourcePath)).toBeVisible();
      await expect(page.locator(".oc-project-document__plain")).toContainText(content);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C071", step: "project-resource-file-readable", visible: "上传确认后文件出现在当前目录并直接打开原始正文",
        authority: { project: persona.project, path: sourcePath, content_length: content.length, encoding: "base64-upload" }, founder_review: "上传前的确认与上传后的打开是否顺手",
      });
    });

    await test.step("C072 使用页面拿到的当前 etag 移动文件", async () => {
      const moved = page.waitForResponse(projectWrite("move"), { timeout: 60_000 });
      await ribbon(page, "移动").click();
      const form = page.getByRole("dialog", { name: "移动" });
      await form.getByLabel("移动到").fill(movedName);
      await form.getByRole("button", { name: "确定" }).click();
      expect((await moved).status()).toBe(200);
      await expect(page).toHaveURL(new RegExp(`doc=project%3A%2F%2F${persona.project}%2Fcontext%2Fresources%2F${directory}%2F${movedName}`));
      await expect(page.locator(".oc-project-document__plain")).toContainText(content);
      await reloadVerified(page, { waitUntil: "domcontentloaded", timeout: 30_000 });
      await expect(page.locator(".oc-project-document__plain")).toContainText(content);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C072", step: "resource-moved-and-reloaded", visible: "改名移动后的项目引用在刷新后仍读取同一正文",
        authority: { old_path: sourcePath, path: movedPath }, founder_review: "移动语义、目标路径与项目归属是否清楚",
      });
    });

    await test.step("C073 回收后从历史恢复，C074 再刷新确认持久化", async () => {
      expect((await trashSelected(page)).status()).toBe(200);
      const undo = page.locator(".oc-project-undo");
      await expect(undo).toContainText(`已回收「${movedName}」`);
      await expect(treeRow(page, movedPath)).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C073", step: "resource-trashed-into-history", visible: "确认后文件从目录消失，页面给出「恢复」",
        authority: { project: persona.project, path: movedPath, trashed: true, kept_in: "space history" }, founder_review: "回收前的确认和回收后的恢复入口是否让人放心",
      });
      // Recycling keeps the bytes in the space history; 恢复 restores that history entry.
      const restored = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/space/restore", { timeout: 60_000 });
      await undo.getByRole("button", { name: "恢复", exact: true }).click();
      expect((await restored).status()).toBe(200);
      await expect(treeRow(page, movedPath)).toBeVisible();
      await reloadVerified(page, { waitUntil: "domcontentloaded", timeout: 30_000 });
      await expect(treeRow(page, movedPath)).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C074", step: "resource-restored-and-persisted", visible: "从历史恢复的文件刷新后仍在项目目录里",
        authority: { project: persona.project, path: movedPath, restored: true }, founder_review: "回收走历史之后是否没有损失恢复能力与持久性",
      });
    });

    await test.step("清理本 Journey 创建的 Project Resource", async () => {
      await treeRow(page, movedPath).click();
      expect((await trashSelected(page)).status()).toBe(200);
      await expect(treeRow(page, movedPath)).toHaveCount(0);
      await enter(page, `${resourceRoot}%2F${directory}`, /^内容 \/ 资料/);
      expect((await trashSelected(page)).status()).toBe(200);
      await expect(treeRow(page, `resources/${directory}`)).toHaveCount(0);
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/mkdir", status: 201 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/upload", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/move", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/trash", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/space/restore", status: 200 }),
    ]));
    // File operations stay on the Project-scoped authority; only the history restore goes through the space.
    expect(transport.every((item) => item.path.startsWith("/v1/project-resources/") || item.path === "/v1/space/restore" || !item.path.includes("resources/"))).toBe(true);
  } finally {
    await attachJourneyEvidence(testInfo, "J08", mode, timeline, transport);
  }
});
