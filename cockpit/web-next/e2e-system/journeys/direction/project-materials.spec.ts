import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

test("J02 Founder 从 Agent 创建的项目进入材料与策略闭环", journey({
  id: "J02", area: "direction", risk: "high", cases: ["C010", "C011", "C012", "C013", "C014", "C015"],
}), async ({ page }, testInfo) => {
  test.setTimeout(240_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C015 Agent 起草 Goal，Founder 批准后写入 Authority", async () => {
      await enter(page, "/?v=map&kind=goals&area=quality", "质量与可靠性");
      const facts = page.locator("aside.oc-m5-area-facts");
      await expect(facts).toContainText("由 Agent 通过 /ocgoal 起草");
      await expect(facts).toContainText("只有你明确批准后才写入");
      await expect(page.getByRole("link", { name: /Founder 批准的 Goal/ })).toHaveCount(0);

      await enter(page, "/?v=chat", "Resident Hermes");
      await page.getByRole("button", { name: "＋ 新会话" }).click();
      const composer = page.getByLabel("给 Resident Hermes 发消息");
      await composer.fill("请通过 /ocgoal 起草一个 Goal，并在我批准后写入 Authority");
      const started = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/assistant/turns");
      await page.getByRole("button", { name: "发送" }).click();
      const startResponse = await started;
      expect(startResponse.status()).toBe(201);
      const run = await startResponse.json() as { run_id?: string };
      const transcript = page.locator(".oc-m7-transcript");
      await expect(transcript).toContainText("Goal 草案");
      await expect(transcript).toContainText("Founder 批准的 Goal");
      await expect(transcript).toContainText("2099-Q4");
      const approval = page.getByRole("region", { name: "待批准" });
      await expect(approval).toContainText("尚未写入 Authority");
      await approval.scrollIntoViewIfNeeded();
      await expect(approval).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C015", step: "goal-draft-paused-before-authority-write", visible: "Agent 先展示完整 Goal 草案并明确尚未写入，运行停在 Founder 批准门",
        authority: { run_id: run.run_id, command: "/ocgoal", target: "goal://founder-approved-goal", state: "awaiting_approval" }, founder_review: "草案的领域、期限、验收条件和写入后果是否足以做批准决定",
      });

      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/assistant/runs/${run.run_id}/approval`);
      await approval.getByRole("button", { name: "仅这次" }).click();
      expect((await approved).status()).toBe(200);
      await expect(page.getByText("Goal 已经 Founder 批准并写入 Authority；现在可以在目标页复核。", { exact: true }).last()).toBeVisible();

      await enter(page, "/?v=map&kind=goals&area=quality", "质量与可靠性");
      const goal = page.getByRole("link", { name: /Founder 批准的 Goal/ });
      await expect(goal).toContainText("进行中 · 2099-Q4");
      await expect(goal).toContainText("尚无项目承接");
      await goal.click();
      await expect(page).toHaveURL(/obj=goal%3Afounder-approved-goal/);
      await expect(page.getByRole("heading", { level: 1, name: "Founder 批准的 Goal" })).toBeVisible();
      await expect(page.locator("article.oc-m5-goal-object")).toContainText("批准回执与 Goal Authority 事实都能在 Cockpit 中复核");
      await expect(page.locator("aside.oc-m5-object-facts")).toContainText("进行中");
      await page.reload();
      await expect(page.getByRole("heading", { level: 1, name: "Founder 批准的 Goal" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C015", step: "approved-goal-visible-after-reload", visible: "一次性批准后，Agent 经认证 MCP 写入的 Goal 在所有人页面显示领域、状态、期限、验收和未承接缺口，刷新后仍在",
        authority: { provider: "Resident Hermes", capability: "goal/upsert-goal", ref: "goal://founder-approved-goal", area: "quality", status: "active", revision: 1, transport: "authenticated MCP" }, founder_review: "批准结果是否进入正确 Authority，关系缺口是否如实暴露而不是伪装成已承接",
      });
    });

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

    await test.step("C013 打开当前 Project Intent 图并按需读取节点正文", async () => {
      await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "意图" }).click();
      await expect(page.getByText("4 节点", { exact: true })).toBeVisible();
      await expect(page.getByText("1 根意图", { exact: true })).toBeVisible();
      await expect(page.getByText("1 待裁决", { exact: true })).toBeVisible();
      const intent = page.getByRole("button", { name: /验证关键业务路径可以被 Founder 复核/ });
      await expect(intent).toBeVisible();
      await intent.click();
      await expect(page).toHaveURL(/intent=project-intent%3A%2F%2Fsystem-e2e%2FI-000000000013/);
      const body = page.locator("article.oc-m5-reader");
      await expect(body.getByRole("heading", { name: "意图 · 验证关键业务路径可以被 Founder 复核" })).toBeVisible();
      await expect(body).toContainText("关键业务路径必须同时留下自动证据与 Founder 可读证据");
      await page.reload();
      await expect(body).toContainText("关键业务路径必须同时留下自动证据与 Founder 可读证据");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C013", step: "project-intent-body-restored", visible: "项目意图图显示 4 个规范节点、1 个根意图和 1 个待裁决前提；打开根意图后按需正文在刷新后恢复",
        authority: { project: persona.project, intent_ref: "project-intent://system-e2e/I-000000000013", nodes: 4, roots: 1, unsettled: 1 }, founder_review: "意图、约束、前提、证据的层级和待裁决状态是否足以支持项目判断",
      });
    });

    await test.step("C014 从同一 Project 打开长期记忆正文并刷新恢复", async () => {
      await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "记忆" }).click();
      await expect(page.getByText("1 份已索引材料", { exact: true })).toBeVisible();
      await expect(page).toHaveURL(/doc=memory%3A%2F%2Fproject%2Fsystem-e2e/);
      const memory = page.locator("article.oc-m5-reader");
      await expect(memory.getByRole("heading", { name: "projects/system-e2e/memory.md" })).toBeVisible();
      await expect(memory).toContainText("任务执行材料必须经过人工判断后才能提升为长期项目知识");
      await page.reload();
      await expect(memory).toContainText("任务执行材料必须经过人工判断后才能提升为长期项目知识");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C014", step: "project-memory-body-restored", visible: "项目记忆索引自动选中唯一 Authority ref，正文按需读取并在刷新后恢复同一路径",
        authority: { project: persona.project, memory_ref: "memory://project/system-e2e", body: "on-demand", persisted: true }, founder_review: "项目长期记忆的归属、按需读取与执行材料非长期事实的边界是否清楚",
      });
    });

    await test.step("C012 文档策略经过 CAS 保存、刷新验证并恢复原值", async () => {
      await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "文档" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      const enabled = page.getByLabel("启用多文种");
      await expect(enabled).toBeVisible();
      const saveButton = page.locator(".oc-m5-document-save");
      await expect(saveButton).toHaveAccessibleName("规则已保存");
      await expect(saveButton).toBeInViewport();
      const original = await enabled.isChecked();
      await enabled.setChecked(!original);
      const saved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${persona.project}/documents/policy`);
      await expect(saveButton).toHaveAccessibleName("保存文档规则");
      await saveButton.click();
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
      expect.objectContaining({ method: "GET", path: "/api/project-intent/read", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/memory/read", status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
      expect.objectContaining({ method: "POST", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
    ]));
    expect(transport.some((item) => item.method === "POST" && item.path === "/api/projects")).toBe(false);
  } finally {
    await attachJourneyEvidence(testInfo, "J02", mode, timeline, transport);
  }
});
