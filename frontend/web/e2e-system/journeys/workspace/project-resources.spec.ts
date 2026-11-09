import { expect, test, type Page } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

const resourceRoot = `/?v=map&kind=projects&obj=project%3A${persona.project}&ptab=content&path=resources`;

async function openResourceDirectory(page: Page, name: string): Promise<void> {
  await contentEntries(page, name).first().click();
  await expect(page).toHaveURL(new RegExp(`path=resources%2F${name}`));
}

function contentEntries(page: Page, name: string) {
  return page.locator(".oc-m5-resource-tree article > button:first-child").filter({ hasText: name });
}

test("J08 Project Resource 完成目录、文件、移动、回收与恢复闭环", journey({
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
    await test.step("C070 从统一资源页创建隔离目录", async () => {
      await enter(page, resourceRoot, "系统端到端验证");
      await page.getByRole("button", { name: "新建目录" }).click();
      await page.getByLabel("新目录名").fill(directory);
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/mkdir"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      await page.getByRole("button", { name: "创建", exact: true }).click();
      expect((await created).status()).toBe(201);
      await expect(contentEntries(page, directory).first()).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C070", step: "project-resource-directory-created", visible: "新目录直接出现在 Project 的 resources 分支",
        authority: { project: persona.project, path: `project://${persona.project}/context/resources/${directory}`, kind: "directory" }, founder_review: "取消独立资料库后，目录创建入口是否仍自然且归属更清楚",
      });
    });

    await test.step("C071 上传文件并按需读取正文", async () => {
      await openResourceDirectory(page, directory);
      const uploaded = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/upload"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      await page.locator(".oc-m5-resource-upload input[type=file]").setInputFiles({
        name: sourceName, mimeType: "text/plain", buffer: Buffer.from(content),
      });
      expect((await uploaded).status()).toBe(200);
      await expect(contentEntries(page, sourceName).first()).toBeVisible();
      await contentEntries(page, sourceName).first().click();
      await expect(page.locator(".oc-m5-resource-document pre")).toContainText(content);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C071", step: "project-resource-file-readable", visible: "上传文件可从 Project 目录打开并读取原始正文",
        authority: { project: persona.project, path: sourcePath, content_length: content.length, encoding: "base64-upload" }, founder_review: "原资料库上传和按需读取能力是否完整迁入普通 Resource",
      });
    });

    await test.step("C072 使用页面拿到的当前 etag 移动文件", async () => {
      const moved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/move"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      await page.getByLabel("移动 / 归档到").fill(movedName);
      await page.getByRole("button", { name: "移动", exact: true }).click();
      expect((await moved).status()).toBe(200);
      await expect(page).toHaveURL(new RegExp(`doc=project%3A%2F%2F${persona.project}%2Fcontext%2Fresources%2F${directory}%2F${movedName}`));
      await expect(page.locator(".oc-m5-resource-document pre")).toContainText(content);
      await page.reload({ waitUntil: "domcontentloaded", timeout: 30_000 });
      await expect(page.locator(".oc-m5-resource-document pre")).toContainText(content);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C072", step: "resource-moved-and-reloaded", visible: "CAS 移动后的 canonical Project ref 在刷新后仍读取同一正文",
        authority: { old_path: sourcePath, path: movedPath }, founder_review: "移动语义、目标路径与 Project 归属是否清楚",
      });
    });

    await test.step("C073 回收后凭本次收据恢复，C074 再刷新确认持久化", async () => {
      await enter(page, `${resourceRoot}%2F${directory}`, "系统端到端验证");
      const trashed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/trash"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      await contentEntries(page, movedName).click();
      await page.getByRole("button", { name: `回收 ${movedName}`, exact: true }).click();
      expect((await trashed).status()).toBe(200);
      await expect(page.getByText("本次会话可撤销")).toBeVisible();
      await expect(page.getByRole("button", { name: "恢复", exact: true })).toBeVisible();
      await expect(contentEntries(page, movedName)).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C073", step: "resource-trashed-with-visible-receipt", visible: "文件从 Project Resource 列表消失，页面显示本次会话恢复入口",
        authority: { project: persona.project, path: movedPath, trashed: true }, founder_review: "回收反馈与撤销入口是否保持原资料库的安全感",
      });
      const restored = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/restore"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      await page.getByRole("button", { name: "恢复", exact: true }).click();
      expect((await restored).status()).toBe(200);
      const restoredFile = contentEntries(page, movedName).first();
      await expect(restoredFile).toBeVisible();
      await page.reload({ waitUntil: "domcontentloaded", timeout: 30_000 });
      await expect(restoredFile).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C074", step: "resource-restored-and-persisted", visible: "文件回收、撤销恢复并刷新后仍存在于 Project Resource",
        authority: { project: persona.project, path: movedPath, restored: true }, founder_review: "模型合并后是否没有损失恢复能力与持久性",
      });
    });

    await test.step("清理本 Journey 创建的 Project Resource", async () => {
      const trashedFile = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/trash"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      const restoredFile = contentEntries(page, movedName).first();
      await restoredFile.click();
      await page.getByRole("button", { name: `回收 ${movedName}`, exact: true }).click();
      expect((await trashedFile).status()).toBe(200);
      await expect(contentEntries(page, movedName)).toHaveCount(0);
      await enter(page, resourceRoot, "系统端到端验证");
      const directoryEntry = contentEntries(page, directory).first();
      await expect(directoryEntry).toBeVisible();
      await directoryEntry.click();
      const trashedDirectory = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-resources/trash"
        && response.request().postDataJSON()?.subject_ref === `project://${persona.project}`, { timeout: 60_000 });
      await page.getByRole("button", { name: "回收当前目录", exact: true }).click();
      expect((await trashedDirectory).status()).toBe(200);
      await expect(directoryEntry).toHaveCount(0);
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/mkdir", status: 201 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/upload", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/move", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/trash", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-resources/restore", status: 200 }),
    ]));
    // Every Resource operation stays inside the Project-scoped authority; there is no standalone library route.
    expect(transport.every((item) => item.path.startsWith("/v1/project-resources/") || !item.path.includes("resources/"))).toBe(true);
  } finally {
    await attachJourneyEvidence(testInfo, "J08", mode, timeline, transport);
  }
});
