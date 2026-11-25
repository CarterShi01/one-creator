import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona, reloadVerified } from "../../support/persona";

test("J02 Founder 在项目页复核目标、上级、标签与资料", journey({
  id: "J02", area: "direction", risk: "high", cases: ["C010", "C011", "C014"],
}), async ({ page }, testInfo) => {
  test.setTimeout(600_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C011 Cockpit 只给 Agent 创建入口，列出已有 Project", async () => {
      await enter(page, "/?v=projects", "项目");
      // 新建项目 copies one sentence for an Agent; the page has no project form of its own.
      const create = page.getByRole("toolbar", { name: "功能区" }).locator('[data-action="project/create"]');
      await expect(create).toHaveAttribute("data-kind", "agent");
      await expect(page.locator(".oc-project-collection form")).toHaveCount(0);
      // The first screen is a ranked card wall without a search box (spec 6.3).
      await expect(page.getByRole("searchbox", { name: "搜索项目" })).toHaveCount(0);
      await expect(page.locator(`.oc-collection [data-project-row="${persona.project}"]`)).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C011", step: "agent-only-project-origin", visible: "「新建项目」是复制给 Agent 的一句话，项目页本身没有创建表单；已有项目是首屏的卡片",
        authority: { project: persona.project, creation_surface: "agent-only" }, founder_review: "项目从哪里来是否一眼明白",
      });
    });

    await test.step("C010 Project 树、标签和上级在同一对象上保持一致", async () => {
      await enter(page, "/?v=projects", "项目");
      const goal = page.locator('.oc-collection [data-project-row="system-e2e-readiness"]');
      await expect(goal).toBeVisible();
      await goal.click();
      await expect(page).toHaveURL(/obj=project%3Asystem-e2e-readiness/);
      await expect(page.getByRole("heading", { level: 1, name: "端到端验证闭环" })).toBeVisible();

      await enter(page, `/?v=projects&obj=project%3A${persona.project}`, "系统端到端验证");
      const facts = page.locator(".oc-project-facts");
      await expect(facts).toContainText("质量与可靠性");
      await expect(facts.getByRole("button", { name: "goal:system-e2e-readiness" })).toBeVisible();
      await reloadVerified(page);
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C010", step: "project-tree-identity-restored", visible: "Area 与 Goal 都表现为 Project；上级与标签写在项目事实里，刷新后仍是同一对象",
        authority: { project: persona.project, parent: "quality", types: ["goal"], tags: ["category:verification", "goal:system-e2e-readiness"] }, founder_review: "树层级与无行为标签是否已经足够表达领域、目标和承接语义",
      });
    });

    await test.step("C014 从同一项目内容目录打开原长期记忆并刷新恢复", async () => {
      await page.locator('.oc-explorer [data-resource-path="resources"]').click();
      await page.locator('.oc-explorer [data-resource-path="resources/memory.md"]').click();
      await expect(page).toHaveURL(/doc=project%3A%2F%2Fsystem-e2e%2Fcontext%2Fresources%2Fmemory\.md/);
      const memory = page.locator("article.oc-project-document");
      await expect(memory).toContainText("任务执行材料必须经过人工判断后才能提升为长期项目知识");
      await reloadVerified(page);
      await expect(memory).toContainText("任务执行材料必须经过人工判断后才能提升为长期项目知识");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C014", step: "former-memory-is-project-resource", visible: "原项目记忆是「资料」目录里的一页，正文按需读取且刷新恢复",
        authority: { project: persona.project, resource_ref: "project://system-e2e/context/resources/memory.md", body: "on-demand", persisted: true }, founder_review: "记忆功能是否完整保留，同时不再要求理解 Memory 顶层模型",
      });
    });

    expect(transport).toEqual(expect.arrayContaining([
      // The Project object page is composed in the browser from the Project list and Work board totals.
      expect.objectContaining({ method: "GET", path: "/v1/projects", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/project-resources/read", status: 200 }),
    ]));
    // A Goal is a Project, never a separate top-level object read.
    expect(transport.some((item) => item.method === "GET" && item.path.startsWith("/v1/goal"))).toBe(false);
    // OC starts no Agent and steers no held Task on the Founder's behalf.
    expect(transport.filter((item) => item.method === "POST" && (item.path.startsWith("/v1/work/lease/")
      || item.path === "/v1/work/agents/ping" || item.path === "/v1/sessions"))).toEqual([]);
  } finally {
    await attachJourneyEvidence(testInfo, "J02", mode, timeline, transport);
  }
});
