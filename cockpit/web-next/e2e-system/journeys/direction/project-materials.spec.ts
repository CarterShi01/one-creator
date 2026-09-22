import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

test("J02 Founder 从 Agent 创建的项目进入材料与策略闭环", journey({
  id: "J02", area: "direction", risk: "high", cases: ["C010", "C011", "C012"],
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C011 Cockpit 只呈现 Agent 创建入口说明和已有 Project", async () => {
      await enter(page, "/?v=map&kind=projects", "项目");
      const origin = page.locator("aside.oc-m5-project-create");
      await expect(origin.getByRole("heading", { name: "项目从 Agent 创建" })).toBeVisible();
      await expect(origin).toContainText("默认绑定 Agent 当前目录");
      await expect(origin).toContainText("只允许从 Agent 已绑定的 Workspace 中选择");
      await expect(origin.locator("form")).toHaveCount(0);
      await expect(page.getByRole("link", { name: /系统端到端验证/ })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C011", step: "agent-only-project-origin", visible: "Cockpit 不提供创建表单，只说明 Agent 当前目录默认绑定并列出已有项目",
        authority: { project: persona.project, creation_surface: "agent-only" }, founder_review: "创建边界是否明确，已有项目是否自然可选",
      });
    });

    await test.step("C010 项目索引、对象身份和材料导航保持同一 Project", async () => {
      await enter(page, "/?v=map&kind=goals&area=quality", "质量与可靠性");
      const goalLink = page.getByRole("link", { name: /端到端验证闭环/ });
      await expect(goalLink).toBeVisible();
      await Promise.all([
        page.waitForURL(/obj=goal%3Asystem-e2e-readiness/),
        goalLink.click(),
      ]);
      await expect(page.getByRole("heading", { level: 1, name: "端到端验证闭环" })).toBeVisible();
      const projectEvidence = page.getByRole("button", { name: /系统端到端验证/ });
      await expect(projectEvidence).toBeVisible();
      await projectEvidence.click();
      await expect(page).toHaveURL(new RegExp(`obj=project%3A${persona.project}`));
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      const materials = page.getByRole("navigation", { name: "项目材料" });
      await expect(materials.getByRole("link")).toHaveText(["概览", "意图", "记忆", "文档", "知识提升", "任务"]);
      await expect(page.getByText("质量与可靠性 → 端到端验证闭环")).toBeVisible();
      await page.reload();
      await expect(page.getByRole("navigation", { name: "业务导航" })).toBeVisible();
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C010", step: "project-identity-restored", visible: "从 Area 的 Goal 进入承接 Project，刷新后仍保持同一项目、目标关系与六类材料入口",
        authority: { project: persona.project, goal: "system-e2e-readiness", area: "quality" }, founder_review: "从领域目标到承接项目的关系、项目身份和下一步是否清楚",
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
      expect.objectContaining({ method: "GET", path: "/api/space/goal/system-e2e-readiness", status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/space/project/${persona.project}`, status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
      expect.objectContaining({ method: "POST", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
    ]));
    expect(transport.some((item) => item.method === "POST" && item.path === "/api/projects")).toBe(false);
  } finally {
    await attachJourneyEvidence(testInfo, "J02", mode, timeline, transport);
  }
});
