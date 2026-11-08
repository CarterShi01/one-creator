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
    await test.step("C015 通用 Provider 观察面保留 Project 上下文但不代写 Authority", async () => {
      await enter(page, "/?v=map&kind=projects", "项目");
      await expect(page.getByRole("link", { name: /Founder 批准的 Goal/ })).toHaveCount(0);

      await enter(page, "/?v=chat&provider_target=project%3A%2F%2Ffounder-approved-goal", "Agent 能力");
      const providers = page.getByRole("region", { name: "外部 Agent 能力", exact: true });
      await expect(providers).toContainText("project://founder-approved-goal");
      await expect(providers).toContainText("此处只展示 Provider 上报事实");
      await expect(providers.getByRole("textbox")).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C015", step: "project-context-at-generic-provider-boundary", visible: "项目上下文进入通用 Provider 观察面，不在产品中代发原生聊天或批准写入",
        authority: { target: "project://founder-approved-goal", write_performed: false, execution_owner: "external-provider" }, founder_review: "是否区分通用接入与外部 Agent 的实际执行",
      });
      await enter(page, "/?v=map&kind=projects", "项目");
      await page.getByRole("searchbox", { name: "查找项目" }).fill("Founder 批准的 Goal");
      const goal = page.getByRole("treeitem", { name: /Founder 批准的 Goal/ });
      await expect(goal).toHaveCount(0);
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
        && new URL(response.url()).pathname === "/v1/project-documents/policy"
        && response.request().postDataJSON()?.slug === persona.project);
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
        && new URL(response.url()).pathname === "/v1/project-documents/policy"
        && response.request().postDataJSON()?.slug === persona.project);
      await page.getByRole("button", { name: "保存规则" }).click();
      expect((await restored).status()).toBe(200);
    });

    expect(transport).toEqual(expect.arrayContaining([
      // The Project object page is composed in the browser from the Project list and its Intent graph.
      expect.objectContaining({ method: "GET", path: "/v1/projects", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/project-intent/graph", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/project-intent/read", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/project-resources/read", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/project-documents/policy", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/project-documents/policy", status: 200 }),
    ]));
    // A Goal is a Project, never a separate top-level object read.
    expect(transport.some((item) => item.method === "GET" && item.path.startsWith("/v1/goal"))).toBe(false);
    // No native turn or Session start is sent on the Founder's behalf.
    expect(transport.filter((item) => item.method === "POST" && (item.path === "/v1/runtime-session/start"
      || item.path.startsWith("/v1/hands/task-sessions/") || item.path === "/v1/sessions"))).toEqual([]);
  } finally {
    await attachJourneyEvidence(testInfo, "J02", mode, timeline, transport);
  }
});
