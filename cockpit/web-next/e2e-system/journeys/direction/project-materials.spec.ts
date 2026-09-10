import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

test("J02 Founder 从项目创建进入材料与策略闭环", journey({
  id: "J02", area: "direction", risk: "high", cases: ["C010", "C011", "C012"],
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C011 预览并创建一个新的 Project Authority 对象", async () => {
      const slug = "system-e2e-created";
      const title = "系统 E2E 新建项目";
      await enter(page, "/?v=map&kind=projects", "项目");
      const creator = page.locator("aside.oc-m5-project-create");
      await creator.getByLabel("项目 ID").fill(slug);
      await creator.getByLabel("项目名称").fill(title);
      await creator.getByLabel("派活边界").fill("验证 Cockpit Next 项目创建、权威持久化与深链恢复。 ");
      await creator.getByLabel("项目类别").selectOption("lab");
      const area = await creator.getByLabel("长期领域").inputValue();
      expect(area).not.toBe("");
      await creator.getByRole("button", { name: "预览创建" }).click();
      const review = page.getByRole("alertdialog", { name: "确认创建项目" });
      await expect(review).toContainText(title);
      await expect(review).toContainText(`project:${slug}`);
      await expect(review).toContainText(area);

      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/projects");
      await review.getByRole("button", { name: "确认创建" }).click();
      const response = await created;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { slug?: string; state?: string; result?: { project?: { revision?: number } } };
      expect(payload).toMatchObject({ slug, state: "applied" });
      await expect(page).toHaveURL(new RegExp(`obj=project%3A${slug}`));
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await page.reload();
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await page.getByRole("link", { name: "返回项目" }).click();
      await expect(page.getByRole("link", { name: new RegExp(title) })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C011", step: "project-created-and-recovered", visible: "预览确认后进入新 Project；刷新深链与返回索引后仍可找到同一对象",
        authority: { project: slug, title, area, category: "lab", state: "applied" }, founder_review: "项目 ID、领域、类别和派活边界的预览是否足以避免误建，创建后的落点是否自然",
      });
    });

    await test.step("C010 项目索引、对象身份和材料导航保持同一 Project", async () => {
      await enter(page, "/?v=map&kind=projects", "项目");
      const projectLink = page.getByRole("link", { name: /系统端到端验证/ });
      await expect(projectLink).toBeVisible();
      await projectLink.click();
      await expect(page).toHaveURL(new RegExp(`obj=project%3A${persona.project}`));
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      const materials = page.getByRole("navigation", { name: "项目材料" });
      await expect(materials.getByRole("link")).toHaveText(["概览", "意图", "记忆", "文档", "知识提升", "任务"]);
      await page.reload();
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C010", step: "project-identity-restored", visible: "项目索引进入对象后刷新仍保持同一项目与六类材料入口",
        authority: { project: persona.project }, founder_review: "从项目列表到项目工作面的身份和下一步是否清楚",
      });
    });

    await test.step("C012 文档策略经过 CAS 保存、刷新验证并恢复原值", async () => {
      await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "文档" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      const enabled = page.getByLabel("启用多文种");
      await expect(enabled).toBeVisible();
      const original = await enabled.isChecked();
      await enabled.setChecked(!original);
      const saved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${persona.project}/documents/policy`);
      await page.getByRole("button", { name: "保存文档规则" }).click();
      expect((await saved).status()).toBe(200);
      await expect(page.getByRole("button", { name: "规则已保存" })).toBeDisabled();
      await page.reload();
      await expect(page.getByLabel("启用多文种")).toBeChecked({ checked: !original });
      await checkpoint(page, testInfo, timeline, {
        case_id: "C012", step: "policy-persisted", visible: "文档策略保存后整页刷新仍为新值",
        authority: { project: persona.project, enabled: !original }, founder_review: "六类文档策略和保存反馈是否容易理解",
      });

      // Full mode must not leave configuration drift in the designated review
      // project. Restoration is itself a second visible CAS mutation.
      await page.getByLabel("启用多文种").setChecked(original);
      const restored = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${persona.project}/documents/policy`);
      await page.getByRole("button", { name: "保存文档规则" }).click();
      expect((await restored).status()).toBe(200);
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/api/projects", status: 201 }),
      expect.objectContaining({ method: "GET", path: `/api/space/project/${persona.project}`, status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
      expect.objectContaining({ method: "POST", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J02", mode, timeline, transport);
  }
});
