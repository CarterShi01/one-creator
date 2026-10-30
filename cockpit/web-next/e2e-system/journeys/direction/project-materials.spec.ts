import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

test("J02 Founder 在统一 Project 树中复核目标、资源与策略", journey({
  id: "J02", area: "direction", risk: "high", cases: ["C010", "C011", "C012", "C013", "C014", "C015"],
}), async ({ page }, testInfo) => {
  test.setTimeout(600_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C015 Agent 通过 goal Type Role 起草 Project，Founder 批准后写入 Authority", async () => {
      await enter(page, "/?v=map&kind=projects", "项目");
      await expect(page.getByRole("link", { name: /Founder 批准的 Goal/ })).toHaveCount(0);

      await enter(page, "/?v=chat", "Resident Hermes");
      await page.getByRole("button", { name: "＋ 新会话" }).click();
      const composer = page.getByLabel("给 Resident Hermes 发消息");
      await composer.fill("请创建一个 goal Type Project；先解析并使用 team/goal Role，在我批准后写入 Authority");
      const started = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/assistant/turns");
      await page.getByRole("button", { name: "发送" }).click();
      const startResponse = await started;
      expect(startResponse.status()).toBe(201);
      const run = await startResponse.json() as { run_id?: string };
      const transcript = page.locator(".oc-m7-transcript");
      await expect(transcript).toContainText("goal Type Project 草案");
      await expect(transcript).toContainText("team/goal");
      await expect(transcript).toContainText("Founder 批准的 Goal");
      await expect(transcript).toContainText("2099-Q4");
      const approval = page.getByRole("region", { name: "待批准" });
      await expect(approval).toContainText("尚未写入 Authority");
      await approval.scrollIntoViewIfNeeded();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C015", step: "goal-project-draft-paused-before-write", visible: "Agent 解析 team/goal，展示带 parent、Type、Tag、期限和成功标准的 Project 草案，并停在 Founder 批准门",
        authority: { run_id: run.run_id, command: "/project", target: "project://founder-approved-goal", types: ["goal"], required_roles: ["team/goal"], tags: ["state:active"], state: "awaiting_approval" }, founder_review: "Project 身份、上级、强制 Type Role、约束资源和写入后果是否足以做批准决定",
      });

      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/assistant/runs/${run.run_id}/approval`);
      await approval.getByRole("button", { name: "仅这次" }).click();
      expect((await approved).status()).toBe(200);
      await expect(page.getByText("goal Type Project 已经由 team/goal 完成 Founder 批准并写入 Authority；现在可以在项目资源页复核。", { exact: true }).last()).toBeVisible();

      await enter(page, "/?v=map&kind=projects", "项目");
      await page.getByRole("searchbox", { name: "查找项目" }).fill("Founder 批准的 Goal");
      const goal = page.getByRole("treeitem", { name: /Founder 批准的 Goal/ });
      await expect(goal).toBeVisible();
      await goal.click();
      await expect(page).toHaveURL(/obj=project%3Afounder-approved-goal/);
      await expect(page.getByRole("heading", { level: 1, name: "Founder 批准的 Goal" })).toBeVisible();
      await expect(page.locator("aside.oc-m5-object-facts")).toContainText("质量与可靠性");
      await expect(page.getByRole("button", { name: "类型 · goal" })).toBeVisible();
      await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容" }).click();
      await page.getByRole("button", { name: /resources/ }).click();
      await page.getByRole("button", { name: /^文件 goal\.md/ }).click();
      const resource = page.locator("article.oc-m5-resource-document");
      await expect(resource).toContainText("## Horizon");
      await expect(resource).toContainText("批准回执与 Goal Authority 事实都能在 Cockpit 中复核");
      await page.reload();
      await expect(resource).toContainText("2099-Q4");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C015", step: "approved-goal-project-resource-visible-after-reload", visible: "批准后只新增普通 Project 与普通 Resource；goal 行为来自强制 Type Role，期限和成功标准刷新后仍可读",
        authority: { provider: "Resident Hermes", capabilities: ["project/types/resolve", "team/goal", "project/create-project", "project/resource/write"], ref: "project://founder-approved-goal", resource_ref: "project://founder-approved-goal/context/resources/goal.md", parent: "quality", types: ["goal"], tags: ["state:active"] }, founder_review: "批准结果是否进入统一 Project/Resource Authority，而非复活 Goal 特例",
      });
    });

    await test.step("C011 Cockpit 只呈现 Agent 创建入口说明和已有 Project", async () => {
      await enter(page, "/?v=map&kind=projects", "项目");
      const origin = page.locator(".oc-project-index-welcome aside");
      await expect(origin).toContainText("创建项目");
      await expect(origin).toContainText("项目仍由 Agent 创建");
      await expect(origin).toContainText("parent 关系");
      await expect(origin.locator("form")).toHaveCount(0);
      await page.getByRole("searchbox", { name: "查找项目" }).fill(persona.project);
      await expect(page.locator(`[data-project-row="${persona.project}"]`)).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C011", step: "agent-only-project-origin", visible: "Cockpit 不提供第二套创建模型；Agent 创建普通 Project，Workspace 仅在执行需要时另行绑定",
        authority: { project: persona.project, creation_surface: "agent-only", workspace_optional: true }, founder_review: "Project 作为通用容器与可选执行目录的边界是否明确",
      });
    });

    await test.step("C010 Project 树、标签视角和材料导航保持同一对象", async () => {
      await enter(page, "/?v=map&kind=projects", "项目");
      await page.getByRole("searchbox", { name: "查找项目" }).fill("端到端验证闭环");
      const goalLink = page.getByRole("treeitem", { name: /端到端验证闭环/ });
      await expect(goalLink).toBeVisible();
      await goalLink.click();
      await expect(page).toHaveURL(/obj=project%3Asystem-e2e-readiness/);
      await expect(page.getByRole("heading", { level: 1, name: "端到端验证闭环" })).toBeVisible();
      await expect(page.getByRole("button", { name: "类型 · goal" })).toBeVisible();

      await enter(page, `/?v=map&kind=projects&obj=project%3A${persona.project}`, "系统端到端验证");
      const materials = page.getByRole("navigation", { name: "项目页面" });
      await expect(materials.getByRole("link")).toHaveText(["概况", "内容", "工作"]);
      await expect(page.locator("aside.oc-m5-object-facts")).toContainText("质量与可靠性");
      await expect(page.getByText("#goal:system-e2e-readiness", { exact: true })).toBeVisible();
      await page.reload();
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C010", step: "project-tree-identity-restored", visible: "Area 与 Goal 都表现为 Project；parent 形成树，Type 绑定强制 Role，Tag 只形成视角，刷新后仍是同一对象和固定页面",
        authority: { project: persona.project, parent: "quality", types: ["goal"], required_roles: ["team/goal"], tags: ["category:verification", "goal:system-e2e-readiness"] }, founder_review: "树层级、强制 Type Role 与无行为标签是否已经足够表达领域、目标和承接语义",
      });
    });

    await test.step("C013 打开当前 Project Intent 图并按需读取节点正文", async () => {
      await page.getByRole("navigation", { name: "概况视图" }).getByRole("link", { name: "意图" }).click();
      await expect(page.getByText("4 节点", { exact: true })).toBeVisible();
      await expect(page.getByText("1 根意图", { exact: true })).toBeVisible();
      await expect(page.getByText("1 待裁决", { exact: true })).toBeVisible();
      await page.getByRole("button", { name: /验证关键业务路径可以被 Founder 复核/ }).click();
      const body = page.locator("article.oc-m5-reader");
      await expect(body).toContainText("关键业务路径必须同时留下自动证据与 Founder 可读证据");
      await page.reload();
      await expect(body).toContainText("关键业务路径必须同时留下自动证据与 Founder 可读证据");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C013", step: "project-intent-body-restored", visible: "Project Intent 仍保留意图、约束、前提与证据治理，模型简化没有删除项目内能力",
        authority: { project: persona.project, intent_ref: "project-intent://system-e2e/I-000000000013", nodes: 4, roots: 1, unsettled: 1 }, founder_review: "Intent 作为 Project 内部能力而非顶层概念是否清楚",
      });
    });

    await test.step("C014 从同一 Project Resource 树打开原长期记忆并刷新恢复", async () => {
      await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容" }).click();
      await page.getByRole("button", { name: /resources/ }).click();
      await page.getByRole("button", { name: /^文件 memory\.md/ }).click();
      await expect(page).toHaveURL(/doc=project%3A%2F%2Fsystem-e2e%2Fcontext%2Fresources%2Fmemory\.md/);
      const memory = page.locator("article.oc-m5-resource-document");
      await expect(memory).toContainText("任务执行材料必须经过人工判断后才能提升为长期项目知识");
      await page.reload();
      await expect(memory).toContainText("任务执行材料必须经过人工判断后才能提升为长期项目知识");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C014", step: "former-memory-is-project-resource", visible: "原项目记忆以普通 Resource 出现在同一目录树，正文按需读取且刷新恢复",
        authority: { project: persona.project, resource_ref: "project://system-e2e/context/resources/memory.md", body: "on-demand", persisted: true }, founder_review: "记忆功能是否完整保留，同时不再要求理解 Memory 顶层模型",
      });
    });

    await test.step("C012 资源页内的长期文档策略经过 CAS 保存并恢复原值", async () => {
      await page.getByRole("navigation", { name: "内容视图" }).getByRole("link", { name: "长期文档" }).click();
      await page.getByText("长期文档保存规则", { exact: true }).click();
      const enabled = page.getByLabel("启用长期文档分类");
      await expect(enabled).toBeVisible();
      const original = await enabled.isChecked();
      await enabled.setChecked(!original);
      const saved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${persona.project}/documents/policy`);
      await page.getByRole("button", { name: "保存规则" }).click();
      expect((await saved).status()).toBe(200);
      await expect(page.getByRole("button", { name: "规则已保存" })).toBeDisabled();
      await page.reload();
      await page.getByText("长期文档保存规则", { exact: true }).click();
      await expect(page.getByLabel("启用长期文档分类")).toBeChecked({ checked: !original });
      await checkpoint(page, testInfo, timeline, {
        case_id: "C012", step: "resource-policy-persisted", visible: "原文档策略作为资源页设置保留，保存后整页刷新仍为新值",
        authority: { project: persona.project, enabled: !original }, founder_review: "能力是否保留但不再占据独立文档页面",
      });
      await page.getByLabel("启用长期文档分类").setChecked(original);
      const restored = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${persona.project}/documents/policy`);
      await page.getByRole("button", { name: "保存规则" }).click();
      expect((await restored).status()).toBe(200);
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "GET", path: `/api/space/project/${persona.project}`, status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/project-intent/read", status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${persona.project}/resources/read`, status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
      expect.objectContaining({ method: "POST", path: `/api/projects/${persona.project}/documents/policy`, status: 200 }),
    ]));
    expect(transport.some((item) => item.method === "GET" && item.path.startsWith("/api/space/goal/"))).toBe(false);
  } finally {
    await attachJourneyEvidence(testInfo, "J02", mode, timeline, transport);
  }
});
