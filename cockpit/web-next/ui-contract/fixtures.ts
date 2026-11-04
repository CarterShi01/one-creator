import type { Page } from "@playwright/test";

export async function mockProbeApi(page: Page) {
  await page.route("**/api/health", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ ok: true, facade: "OC App test facade" }),
  }));
  await page.route("**/api/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({
      login_required: true,
      authed: true,
      user: "founder",
      principal: {
        kind: "founder",
        id: "e2e",
        identity: { email: "builder@example.com", display_name: "Private Builder" },
        permissions: ["assistant.use", "schedule.manage", "team.govern", "team.optimize", "information.manage", "architecture.use", "runtime.infrastructure", "runtime.workbench"],
      },
    }),
  }));
}

export async function mockHomeApi(page: Page) {
  let planId = "free";
  let activationStatus = "free";
  let activationPolls = 0;
  let checkoutStatus = "pending";
  let componentsRevision = 1;
  let enabledComponents = ["core", "projects", "work", "expert_teams"];
  await page.route("**/api/home", (route) => {
    if (activationStatus === "activating") {
      activationPolls += 1;
      if (activationPolls >= 3) activationStatus = "ready";
    }
    return route.fulfill({ json: {
    schema: "contextoctopus.home/1",
    account: { id: "acct_builder", email: "builder@example.com", display_name: "Private Builder" },
    instances: [{
      id: "private-beijing-01", name: "My private brain", placement: "existing_server",
      status: "ready", status_reason: "healthy", cockpit_path: "/cockpit", version: "0.1.0",
      last_seen_at: "2026-10-30T08:00:00Z", plan_id: planId, activation_status: activationStatus,
      enabled_components: enabledComponents, components_revision: componentsRevision, primary: true,
    }],
    primary_instance_id: "private-beijing-01", next_action: "open_cockpit",
    catalog_version: 1, billing_mode: "preview",
    } });
  });
  await page.route("**/api/home/catalog", (route) => route.fulfill({ json: {
    schema: "contextoctopus.catalog/1", version: 1,
    plans: [
      { id: "free", name: "Free", audience: "Personal", capabilities: ["lifecycle.full"], self_serve: true, billing: null },
      { id: "personal_pro", name: "Personal Pro", audience: "Power user", capabilities: ["work.automation"], self_serve: true, billing: { currency: "usd", amount_minor: 1900, interval: "month" } },
    ],
    components: [
      { id: "core", name: "Core", promise: "Private system", required: true, default_enabled: true },
      { id: "projects", name: "Projects", promise: "Durable context", required: false, default_enabled: true },
      { id: "work", name: "Work", promise: "Execution", required: false, default_enabled: true },
      { id: "expert_teams", name: "Expert Teams", promise: "Reusable expertise", required: false, default_enabled: true },
    ],
  } }));
  await page.route("**/api/home/install-options", (route) => route.fulfill({ json: {
    schema: "contextoctopus.install-options/1",
    options: [
      { placement: "local", status: "available", delivery: "verified_installer", action_label: "Copy verified install command", action_url: null, command: "contextoctopus-installer install --target local", release_version: "0.2.0", reason: null },
      { placement: "recommended_cloud", status: "available", delivery: "provider_marketplace", action_label: "Continue to cloud provider", action_url: "https://marketplace.digitalocean.com/apps/contextoctopus", command: null, release_version: "0.2.0", reason: null },
      { placement: "existing_server", status: "available", delivery: "verified_installer", action_label: "Copy verified install command", action_url: null, command: "contextoctopus-installer install --target existing-server", release_version: "0.2.0", reason: null },
    ],
  } }));
  await page.route("**/api/home/checkouts", async (route) => {
    await assertHomeMutation(route.request());
    checkoutStatus = "pending";
    await route.fulfill({ status: 201, json: checkout(checkoutStatus) });
  });
  await page.route("**/api/home/checkouts/*/complete-preview", async (route) => {
    await assertHomeMutation(route.request());
    checkoutStatus = "completed";
    planId = "personal_pro";
    activationStatus = "activating";
    activationPolls = 0;
    await route.fulfill({ json: checkout(checkoutStatus) });
  });
  await page.route("**/api/home/checkouts/*/cancel", async (route) => {
    await assertHomeMutation(route.request());
    checkoutStatus = "cancelled";
    await route.fulfill({ json: checkout(checkoutStatus) });
  });
  await page.route("**/api/home/claims/preview", async (route) => {
    await assertHomeMutation(route.request());
    await route.fulfill({ json: claim("pending") });
  });
  await page.route("**/api/home/claims/accept", async (route) => {
    await assertHomeMutation(route.request());
    await route.fulfill({ json: claim("claimed") });
  });
  await page.route("**/api/home/instances/*/components", async (route) => {
    await assertHomeMutation(route.request());
    const body = route.request().postDataJSON() as { expected_revision: number; enabled_components: string[] };
    if (body.expected_revision !== componentsRevision) {
      return route.fulfill({ status: 409, json: { error: "components_changed", detail: "Component settings changed. Review the latest selection." } });
    }
    componentsRevision += 1;
    enabledComponents = body.enabled_components;
    return route.fulfill({ json: {
      id: "private-beijing-01", name: "My private brain", placement: "existing_server",
      status: "ready", status_reason: "healthy", cockpit_path: "/cockpit", version: "0.1.0",
      last_seen_at: "2026-10-30T08:00:00Z", plan_id: planId, activation_status: activationStatus,
      enabled_components: enabledComponents, components_revision: componentsRevision, primary: true,
    } });
  });
}

export async function mockEmptyHome(page: Page) {
  await page.unroute("**/api/home");
  await page.route("**/api/home", (route) => route.fulfill({ json: {
    schema: "contextoctopus.home/1",
    account: { id: "acct_new", email: "new@example.com", display_name: "New Builder" },
    instances: [], primary_instance_id: null, next_action: "choose_placement",
    catalog_version: 1, billing_mode: "preview",
  } }));
}

async function assertHomeMutation(request: { method(): string; headerValue(name: string): Promise<string | null> }) {
  if (request.method() !== "POST") throw new Error("Home mutation must use POST");
  const value = await request.headerValue("content-type");
  if (!value?.startsWith("application/json")) throw new Error("Home mutation must use JSON");
}

function checkout(status: string) {
  return {
    id: "co_preview_01", instance_id: "private-beijing-01", instance_name: "My private brain",
    target_plan_id: "personal_pro", catalog_version: 1, currency: "usd", amount_minor: 1900,
    interval: "month", status, status_reason: status === "completed" ? "preview_purchase_completed" : status,
    preview: true, created_at: "2026-10-30T08:00:00Z", updated_at: "2026-10-30T08:00:01Z",
  };
}

function claim(state: string) {
  return {
    claim_id: "clm_preview_01", instance_id: "private-new-01", instance_name: "New private brain",
    placement: "existing_server", version: "0.2.0", key_fingerprint: "ab".repeat(32),
    expires_at: "2030-10-30T08:15:00Z", state,
  };
}

export const m5ProjectFixture = {
  slug: "algorithm_practice", title: "algorithm_practice", status: "active", parent: "learning",
  types: ["goal"], tags: ["knowledge"], description: "建立可复盘的算法训练闭环。", exposure: "private",
  running: 1, blocked: 1, ready: 2,
  attention: { severity: "high", note: "DP 状态定义仍是当前训练瓶颈" },
  project_intent: {
    project_ref: "project:algorithm_practice", fingerprint: "intent-fixture", root_intents: ["project-intent://algorithm_practice/intent-1"], errors: [],
    nodes: [
      { ref: "project-intent://algorithm_practice/intent-1", kind: "intent", state: "accepted", title: "形成稳定的算法推导能力", refinement_mode: "all" },
      { ref: "project-intent://algorithm_practice/assumption-1", kind: "assumption", state: "proposed", title: "瓶颈主要发生在状态定义", truth: "unknown" },
    ],
    edges: [{ source: "project-intent://algorithm_practice/intent-1", relation: "refined_by", target: "project-intent://algorithm_practice/assumption-1" }],
  },
  instances: [{ kind: "card", name: "Task #305", state: "blocked", detail: "DP 状态定义复盘" }],
};

export const m5ParentProjectFixture = {
  slug: "learning", title: "学习", status: "active", types: ["area"], tags: [],
  description: "持续建立可迁移能力。", exposure: "private",
  running: 0, blocked: 0, ready: 0, instances: [],
};

export const m5SpacePageFixture = {
  observed_at: "2026-09-01T20:10:00+08:00",
  projects: [{ key: "root", label: "项目", projects: [m5ParentProjectFixture, m5ProjectFixture] }],
  team: {
    roles: 4,
    divisions: [{ key: "project", label: "项目类型", count: 2 }, { key: "product", label: "产品", count: 1 }, { key: "engineering", label: "工程", count: 1 }],
    portal: {
      stats: { roles: 4, resources: 5, by_kind: [{ kind: "skill", count: 4 }, { kind: "mcp", count: 1 }], marketplaces: 1, pending_drafts: 1 },
      roster: [
        { name: "area", division: "project", hand: "hermes", is_orchestrator: false, does: "约束长期责任域项目。", resources: [{ kind: "skill", names: ["manage-area-project"] }], resource_count: 1 },
        { name: "architect", division: "product", hand: "codex", is_orchestrator: true, does: "约束系统边界并审阅演进证据。", resources: [{ kind: "skill", names: ["architecture-review", "source-grounding"] }, { kind: "mcp", names: ["brain-mcp"] }], resource_count: 3 },
        { name: "goal", division: "project", hand: "hermes", is_orchestrator: false, does: "约束有限结果项目。", resources: [{ kind: "skill", names: ["manage-goal-project"] }], resource_count: 1 },
        { name: "operator", division: "engineering", hand: "claude-code", is_orchestrator: false, does: "维护运行链路与恢复路径。", resources: [{ kind: "skill", names: ["source-grounding"] }, { kind: "mcp", names: ["brain-mcp"] }], resource_count: 2 },
      ],
      resources: [
        { name: "architecture-review", kind: "skill", does: "核对声明边界", source: "one-creator", division: "product", consumers: ["architect"], inherited: [], orphan: false },
        { name: "manage-area-project", kind: "skill", does: "约束长期责任域项目", source: "one-creator", division: "project", consumers: ["area"], inherited: [], orphan: false },
        { name: "manage-goal-project", kind: "skill", does: "约束有限结果项目", source: "one-creator", division: "project", consumers: ["goal"], inherited: [], orphan: false },
        { name: "source-grounding", kind: "skill", does: "绑定事实来源", source: "one-creator", division: "product", consumers: ["architect", "operator"], inherited: ["team"], orphan: false },
        { name: "brain-mcp", kind: "mcp", does: "读取私域事实", source: "core", division: "engineering", consumers: ["architect", "operator"], inherited: [], orphan: false },
      ],
      drafts: [{ draft_id: "draft-m8", kind: "team_resource", status: "candidate", source: "evolution-run", created_at: "2026-09-04T13:00:00+08:00", created_by: "founder", title: "收紧 source-grounding 边界", reason: "跨来源读取缺少拒绝态证据。", effect: "加入 fail-closed 评测。", targets: [{ object_ref: "team-resource:source-grounding" }] }],
      health: [{ kind: "orphan", name: "unused-tool", detail: "声明存在但没有 Role 消费。", severity: "high" }, { kind: "thin_role", name: "operator", detail: "只有两项能力绑定。", severity: "info" }],
      ops: {
        providers: [{ name: "hermes-evolution", kind: "resident", status: "ready", capabilities: ["skill.optimize"], authority_ceiling: "proposal-only", scheduler: "prefect", scheduler_available: true, adopt_exposed: false }],
        runs: [{ run_id: "run-m8", provider: "hermes-evolution", operation: "evolve", skill: "source-grounding", taskset_id: "taskset-m8", routine_id: null, status: "candidate", accepted: false, gate_action: "review", baseline: 0.72, candidate: 0.88, n_tasks: 8, n_sessions: 4, started_at: "2026-09-04T12:00:00+08:00", ended_at: "2026-09-04T12:30:00+08:00", requested_by: "founder", has_proposal: true, draft_id: "draft-m8" }],
        routines: [{ routine_id: "routine-m8", name: "每日能力检查", operation: "evolve", provider: "hermes-evolution", skill: "source-grounding", taskset_id: "taskset-m8", backend: "codex", max_tasks: 8, edit_budget: 2, schedule: { kind: "daily", hour: 9, minute: 30 }, authority_ceiling: "proposal-only", status: "active", created_by: "founder", created_at: "2026-09-01T10:00:00+08:00" }],
        tasksets: [{ taskset_id: "taskset-m8", skill: "source-grounding", reviewed: true, reviewed_by: "founder", reviewed_at: "2026-09-03T10:00:00+08:00", note: "8 条 fail-closed 评测", n_sessions: 4, task_count: 8 }],
        stats: { candidates: 1, active_routines: 1, reviewed_tasksets: 1 },
      },
    },
  },
  infra: [
    { category: "机器", items: [{ name: "core-host", ref: "infra://machine/core-host", title: "Core Host", description: "私域 Authority 与数据承重节点。", layer: "host", platform: "linux", status: "active", declared_in: "substrate/machines/core.yaml", recover_how: "按 core recovery runbook 重建。", presence: true, health: "ok", critical: true, freshness: "20s", expectations: [{ name: "docker-ready", severity: "critical", state: "ok", detail: "daemon reachable", source: "declared" }], impacted_capabilities: ["account", "assistant", "team"] }] },
    { category: "机制", items: [{ name: "assistant-stream", ref: "infra://mechanism/assistant-stream", title: "Assistant Stream", description: "Hermes SSE 事件通道。", domain: "路由调用", layer: "compose", status: "active", declared_in: "ops/compose/stack.yml", recover_how: "restart hermes-agent and panel relay", presence: true, health: "red", critical: true, freshness: "unknown", expectations: [{ name: "sse-ready", severity: "critical", state: "red", detail: "last probe timed out", source: "declared" }], impacted_capabilities: ["assistant.chat", "assistant.events"] }, { name: "unwatched-worker", ref: "infra://mechanism/unwatched-worker", title: "Unwatched Worker", description: "后台清理任务。", domain: "调度编排", layer: "in-container", status: "active", declared_in: "ops/startup-catalog.yaml", presence: true, health: "unknown", critical: false, expectations: [], impacted_capabilities: ["retention"] }] },
    { category: "手", items: [{ name: "beijing-hand", ref: "infra://hand/beijing-hand", title: "Beijing Hand", description: "公网发布席位。", layer: "remote-node", engine: "codex", machine_ref: "infra://machine/beijing", status: "active", declared_in: "account admission", presence: true, health: "skip", critical: false, expectations: [], impacted_capabilities: ["deploy"] }] },
    { category: "账号", items: [{ name: "archive-account", ref: "infra://account/archive", title: "Archive Account", description: "离线归档额度。", layer: "data-store", status: "planned", declared_in: "storage/catalog", presence: false, health: "unknown", critical: true, expectations: [], impacted_capabilities: ["archive"] }] },
  ],
  infra_findings: ["assistant-stream: last probe timed out", "archive-account: declared but absent"],
  sources: { projects: { ok: true, state: "ok", fetched_at: "2026-09-01T20:10:00+08:00" }, team: { ok: true, state: "ok" }, infra: { ok: true, state: "ok" } },
};

export async function mockM5Api(page: Page) {
  await page.route("**/api/space", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(m5SpacePageFixture) }));
  await page.route("**/api/space-index?*", (route) => {
    const url = new URL(route.request().url());
    const query = (url.searchParams.get("q") ?? "").toLowerCase();
    const tag = url.searchParams.get("tag") ?? "";
    const projects = m5SpacePageFixture.projects.flatMap((group) => group.projects).filter((item) =>
      (!query || `${item.title} ${item.slug} ${item.description} ${item.types.join(" ")} ${item.tags.join(" ")}`.toLowerCase().includes(query))
      && (!tag || item.tags.includes(tag)));
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      kind: "projects", observed_at: m5SpacePageFixture.observed_at,
      projects, count: projects.length, total: projects.length,
      next_cursor: null, sources: m5SpacePageFixture.sources,
    }) });
  });
  await page.route("**/api/tasks/board?*", (route) => {
    const url = new URL(route.request().url());
    const status = url.searchParams.get("status") ?? "todo";
    const project = url.searchParams.get("project");
    const query = (url.searchParams.get("q") ?? "").toLowerCase();
    const task = { id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "project://algorithm_practice/work/tasks/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" };
    const tasks = status === task.status && (!project || project === task.project)
      && (!query || `${task.title} ${task.project} ${task.assignee}`.toLowerCase().includes(query)) ? [task] : [];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.task-board-column/2", level: "root", status, project, query, count: tasks.length,
      total: tasks.length, tasks, next_cursor: null,
    }) });
  });
  await page.route("**/api/tasks/dag?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.task-dag/2", project: "algorithm_practice", board: "algorithm", root_id: "305", selected_id: "305",
    cards: [{ id: "303", ref: "task://algorithm/303", project: "algorithm_practice", board: "algorithm", title: "整理三道题的耗时记录",
      description: "汇总状态定义、转移、实现和调试耗时。", status: "done", assignee: "researcher", dependencies: [], dag: { root_id: "305", root_ids: ["305"], role: "task", size: 3 },
      execution: { mode: "automatic", hand: "claude-code", materials_committed: true }, revision: "rev-303" },
      { id: "304", ref: "task://algorithm/304", project: "algorithm_practice", board: "algorithm", title: "比较状态定义瓶颈",
      description: "比较记录并形成可复用判断。", status: "running", assignee: "researcher", dependencies: ["303"], dag: { root_id: "305", root_ids: ["305"], role: "task", size: 3 },
      execution: { mode: "automatic", hand: "claude-code", materials_committed: true }, revision: "rev-304" },
      { id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "project://algorithm_practice/work/tasks/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" }], links: [{ parent: "303", child: "304" }, { parent: "304", child: "305" }], truncated: false,
  }) }));
  await page.route("**/api/space/project/algorithm_practice*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...m5SpacePageFixture, messages: [] }) }));
  await page.route("**/api/projects/algorithm_practice/resources/list?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    const entries = path === "resources" ? [{
      ref: "project://algorithm_practice/context/resources/memory.md", name: "memory.md",
      kind: "file", bytes: 54, etag: "resource-memory",
    }] : [{
      ref: "project://algorithm_practice/context/resources", name: "resources", kind: "directory",
    }, {
      ref: "project://algorithm_practice/context/notes", name: "notes", kind: "directory",
    }, ...["product", "design", "adr", "research", "runbook", "reference"].map((name) => ({
      ref: `project://algorithm_practice/context/${name}`, name, kind: "collection" as const,
      location: "project-resource" as const, enabled: true,
    }))];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      ref: `project://algorithm_practice/context${path ? `/${path}` : ""}`,
      kind: "listing", entries,
    }) });
  });
  await page.route("**/api/projects/algorithm_practice/resources/read?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ref: "project://algorithm_practice/context/resources/memory.md", kind: "file",
    content: "# 训练判断\n\n三次卡顿都发生在状态定义阶段。", encoding: "utf-8",
    bytes: 54, etag: "resource-memory", truncated: false,
  }) }));
  await page.route("**/api/projects/algorithm_practice/documents/policy", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    project_ref: "project://algorithm_practice", revision: 1,
    document_policy: { enabled: true, product: { enabled: true, location: "project-resource" }, design: { enabled: true, location: "project-resource" }, adr: { enabled: true, location: "project-resource" }, research: { enabled: true, location: "project-resource" }, runbook: { enabled: true, location: "project-resource" }, reference: { enabled: true, location: "project-resource" } },
  }) }));
  await page.route("**/api/project-intent/read?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ref: "project-intent://algorithm_practice/assumption-1", content: "记录状态选择、转移推导、实现和调试四段耗时。", bytes: 52, size: 52, truncated: false,
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T20:11:00+08:00", project: "algorithm_practice", board: "algorithm",
    tasks: [{ id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "project://algorithm_practice/work/tasks/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" }],
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks/305", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
    description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"],
    context_ref: "project://algorithm_practice/work/tasks/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
    execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305",
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks/305/execution", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.task-execution/2", observed_at: "2026-09-01T20:11:00+08:00", partial: false,
    task: { id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "project://algorithm_practice/work/tasks/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" },
    bindings: [{ binding: { schema_version: "oc.task-session-binding/1", binding_id: "tsb_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", project: "algorithm_practice", task_id: "305", provider_session_ref: "session-m9", provider_agent_ref: "agent://founder", origin: "manual_created", runner_ref: "runner-main", runner_revision: 4, revision: 2, created_at: "2026-09-04T14:00:00+08:00", released_at: null }, session: { ref: "session-m9", title: "DP 状态定义现场", status: "running", agent_ref: "agent://founder", host_ref: "host://core", runner_online: true, host_online: true, pending_elicitations: 0 }, usage: { input_tokens: 1200, output_tokens: 500, total_tokens: 1700, total_cost_usd: null } }], attempts: [{ attempt_id: "pat_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", prefect_flow_run_ref: "prefect:1", task_revision: "rev-305",
      task_session_binding_id: "tsb_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", runner_ref: "runner-main", runner_revision: 4, resolved_hand: "claude-code", resolved_machine_ref: "machine://core",
      resolved_agent_ref: "agent://founder", resolved_host_ref: "host://core", control_mode: "automation_control", control_revision: 1,
      outcome: "active", outcome_reason: null, completed_at: null }],
    resources: { availability: "available", agents: [{ ref: "agent://founder", name: "Founder Agent", harness: "claude-code" }], hosts: [] },
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks/305/context", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.task-context-view/2", task_ref: "kanban://algorithm_practice/_work/305",
    root_task_id: "305", scope: "task", trust: "working", context_ref: "project://algorithm_practice/work/tasks/305/context",
    documents: [
      { name: "spec.md", edge: "spec", audience: "human", managed: true, present: true,
        ref: "project://algorithm_practice/work/tasks/305/context/spec.md", content: "目标：完成 DP 状态定义复盘。", bytes: 42, etag: "spec-305", truncated: false },
      { name: "brief.md", edge: "contract", audience: "agent", managed: true, present: true,
        ref: "project://algorithm_practice/work/tasks/305/context/brief.md", content: "比较三道题的四段耗时。", bytes: 36, etag: "brief-305", truncated: false },
      { name: "inherited.md", edge: "inherited", audience: "agent", managed: true, present: true,
        ref: "project://algorithm_practice/work/tasks/305/context/inherited.md", content: "上游 #304：状态定义是主要瓶颈。", bytes: 48, etag: "inherited-305", truncated: false },
      { name: "notes.md", edge: "notes", audience: "agent", managed: false, present: false,
        ref: "project://algorithm_practice/work/tasks/305/context/notes.md", content: "", bytes: 0, etag: null, truncated: false },
      { name: "findings.md", edge: "findings", audience: "human+downstream", managed: false, present: false,
        ref: "project://algorithm_practice/work/tasks/305/context/findings.md", content: "", bytes: 0, etag: null, truncated: false },
      { name: "acceptance.md", edge: "acceptance", audience: "human+downstream", managed: false, present: false,
        ref: "project://algorithm_practice/work/tasks/305/context/acceptance.md", content: "", bytes: 0, etag: null, truncated: false },
    ],
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks/305/session-candidates", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ sessions: [] }) }));
}

const m8RoleMapFixtureSource = {
  content_digest: "m8-role-map-digest",
  surfaces: [
    { id: "runtime", label: "运行面", server_ref: "resident://hermes", endpoint: "/mcp", execution: "runtime", gateway_tools: ["oc.invoke"], prompts: ["/team"], counts: { role: 3, skill: 3, tool: 2 }, roots: [{ ref: "team", name: "Team", description: "组织能力运行根。", instructions: "所有写入经 Authority。", uses: [], sources: [{ key: "team", owner: "one-creator", classification: "runtime", source: "oc_app/capabilities/team" }], roles: [{ ref: "team/architect", name: "architect", description: "约束系统边界。", instructions: "只基于声明事实。", uses: ["system"], sources: [{ key: "team", owner: "one-creator", classification: "role", source: "profiles/architect.yaml" }], roles: [], skills: [{ ref: "team/architect/skills/architecture-review", name: "architecture-review", kind: "skill", description: "审阅架构证据。", instructions: "# 架构审阅\n\n## 流程\n\n1. 读取证据。\n2. 核对边界。", uses: [] }, { ref: "team/architect/skills/source-grounding", name: "source-grounding", kind: "skill", description: "绑定来源。", instructions: "# 来源绑定\n\n## 执行流程\n\n1. 找到一手来源。\n2. 把结论绑定到证据。", uses: [] }], tools: [{ ref: "team/architect/tools/records", name: "records.read", kind: "tool", description: "读取回执。", uses: [], read_only: true, input_schema: { type: "object", properties: { receipt_id: { type: "string", description: "要读取的回执 id。" }, include_evidence: { type: "boolean", default: false } }, required: ["receipt_id"] } }] }, { ref: "team/operator", name: "operator", description: "维护运行链路。", instructions: "遵循恢复声明。", uses: [], sources: [{ key: "team", owner: "one-creator", classification: "role", source: "profiles/operator.yaml" }], roles: [], skills: [{ ref: "team/operator/skills/source-grounding", name: "source-grounding", kind: "skill", description: "绑定来源。", instructions: "# 来源绑定\n\n## 执行流程\n\n1. 找到一手来源。\n2. 把结论绑定到证据。", uses: [] }], tools: [{ ref: "team/operator/tools/health", name: "health.read", kind: "tool", description: "读取健康。", uses: [], read_only: true, input_schema: { type: "object", properties: {} } }] }], skills: [], tools: [] }] },
    { id: "architecture", label: "架构面", server_ref: "architecture://oc", endpoint: "/architecture/mcp", execution: "disclosure-only", gateway_tools: ["architecture.describe"], prompts: ["/architecture"], counts: { role: 2, skill: 1, tool: 1 }, roots: [{ ref: "system", name: "System", description: "产品系统结构根。", instructions: "只披露，不执行。", uses: [], sources: [{ key: "architecture", owner: "one-creator-system", classification: "declared", source: "oc_app/modules/operations" }], roles: [{ ref: "system/account", name: "Account Authority", description: "拥有身份与会话真相。", instructions: "密码只存 scrypt hash。", uses: [], sources: [{ key: "account", owner: "account", classification: "authority", source: "oc_app/modules/account" }], roles: [], skills: [{ ref: "system/account/skills/session", name: "session-policy", kind: "skill", description: "会话纪元策略。", instructions: "# 会话策略\n\n1. 先核对账户状态。\n2. 再核对会话纪元。", uses: [] }], tools: [{ ref: "system/account/tools/epoch", name: "session-epoch", kind: "tool", description: "读取会话纪元。", uses: [], read_only: true }] }], skills: [], tools: [] }] },
  ],
};

interface LegacyFixtureSource { key: string; owner: string; classification: string; source: string }
interface LegacyFixtureMember { ref: string; name: string; kind: "skill" | "tool"; description: string; instructions?: string; uses: string[]; read_only?: boolean; input_schema?: Record<string, unknown>; sources?: LegacyFixtureSource[] }
interface LegacyFixtureRole { ref: string; name: string; description: string; instructions: string; uses: string[]; sources: LegacyFixtureSource[]; roles: LegacyFixtureRole[]; skills: LegacyFixtureMember[]; tools: LegacyFixtureMember[] }

function fixtureExtensions(sources: readonly LegacyFixtureSource[] = []) {
  return sources.length ? { "one-creator/source": { items: sources } } : {};
}

function fixtureCatalog(surface: typeof m8RoleMapFixtureSource.surfaces[number]) {
  const nodes: Record<string, unknown>[] = [];
  const visit = (role: LegacyFixtureRole, parent: string | null, ordinal: number): void => {
    const members = [
      ...role.roles.map((node) => ({ ref: node.ref, kind: "role", slot: "child" })),
      ...role.skills.map((node) => ({ ref: node.ref, kind: "skill", slot: "skill" })),
      ...role.tools.map((node) => ({ ref: node.ref, kind: "tool", slot: "tool" })),
    ];
    nodes.push({ ref: role.ref, kind: "role", name: role.name, description: role.description, presentation: null, plane: "model", parent_ref: parent, ordinal, members, uses: role.uses, dependents: [], role: { authored_instructions: role.instructions, effective_instructions: role.instructions, pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: fixtureExtensions(role.sources) });
    role.roles.forEach((child, index) => visit(child, role.ref, index));
    role.skills.forEach((member, index) => nodes.push({ ref: member.ref, kind: "skill", name: member.name, description: member.description, presentation: null, plane: "model", parent_ref: role.ref, ordinal: role.roles.length + index, members: [], uses: member.uses, dependents: [], role: null, skill: { authored_instructions: member.instructions ?? "", effective_instructions: member.instructions ?? "" }, tool: null, extensions: fixtureExtensions(member.sources) }));
    role.tools.forEach((member, index) => nodes.push({ ref: member.ref, kind: "tool", name: member.name, description: member.description, presentation: null, plane: "model", parent_ref: role.ref, ordinal: role.roles.length + role.skills.length + index, members: [], uses: member.uses, dependents: [], role: null, skill: null, tool: surface.execution === "runtime" ? { execution_available: true, read_only: member.read_only ?? false, input_schema: member.input_schema ?? { type: "object", properties: {} } } : { execution_available: false }, extensions: fixtureExtensions(member.sources) }));
  };
  (surface.roots as unknown as LegacyFixtureRole[]).forEach((role, index) => visit(role, null, index));
  return { schema: "contexture.node-catalog/v1" as const, content_digest: `catalog-${surface.id}`, application: { name: `fixture-${surface.id}`, mode: surface.execution, view: "model" as const, detail: "definition" as const, locale: null, execution_bound: surface.execution === "runtime" }, roots: (surface.roots as unknown as LegacyFixtureRole[]).map((role) => role.ref), counts: surface.counts, nodes };
}

export const m8RoleMapFixture = {
  schema: "oc.mcp-role-map/2" as const,
  content_digest: "m8-role-map-digest",
  surfaces: m8RoleMapFixtureSource.surfaces.map(({ counts: _counts, roots: _roots, ...surface }) => ({ ...surface, catalog: fixtureCatalog({ ...surface, counts: _counts, roots: _roots }) })),
};

export const m8TeamTreeFixture = {
  schema: "oc.team-tree/1",
  content_digest: "m8-team-tree-digest",
  surfaces: m8RoleMapFixture.surfaces,
  roster: [
    { name: "architect", division: "engineering", hand: "claude-code", is_orchestrator: true, description: "约束系统边界。", assignable: true },
    { name: "operator", division: "operations", hand: "claude-code", is_orchestrator: false, description: "维护运行链路。", assignable: true },
  ],
};

export async function mockM8OperationsApi(page: Page) {
  await page.route("**/api/system/role-map", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(m8RoleMapFixture) }));
  for (const path of ["role/architect", "role/operator", "team-resource/source-grounding", "infra/assistant-stream", "infra/core-host"]) {
    await page.route(`**/api/space/${path}`, (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...m5SpacePageFixture, messages: [] }) }));
  }
  await page.route("**/api/team/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/tree") && route.request().method() === "GET") {
      await route.fulfill({ contentType: "application/json", body: JSON.stringify(m8TeamTreeFixture) });
      return;
    }
    if (path.endsWith("/acquisition-sources")) {
      await route.fulfill({ contentType: "application/json", body: JSON.stringify({ sources: [], checkers: [], executors: [] }) });
      return;
    }
    if (path.endsWith("/acquisitions") && route.request().method() === "GET") {
      await route.fulfill({ contentType: "application/json", body: JSON.stringify({ tasks: [] }) });
      return;
    }
    if (path.endsWith("/learning") && route.request().method() === "GET") {
      await route.fulfill({ contentType: "application/json", body: JSON.stringify({
        tasks: [], recommendations: [],
        sources: [{ id: "resident-assistant", label: "聊天 Tab 历史 Session", status: "ready" }],
        scheduler: { name: "hermes-team-ops", status: "configured", resident: false },
      }) });
      return;
    }
    const id = path.includes("tasksets") ? "taskset-new" : path.includes("routines") ? "routine-new" : path.includes("runs") ? "run-new" : "team-write";
    await route.fulfill({ status: path.endsWith("/runs") || path.endsWith("/routines") ? 201 : 200, contentType: "application/json", body: JSON.stringify({ ok: true, [path.includes("tasksets") ? "taskset_id" : path.includes("routines") ? "routine_id" : path.includes("runs") ? "run_id" : "decision"]: id, audit: { state: "recorded", receipt_id: `m8-${id}` } }) });
  });
}

export const m9RuntimeCenterFixture = {
  schema_version: "oc.runtime-center/3",
  observed_at: "2026-09-04T14:00:00+08:00",
  partial: false,
  summary: { automation_worker: "online", prefect: "connected", automation_projects: 1, confirmed_workspaces: 1, available_runners: 1, total_runners: 1, online_hosts: 1, running_sessions: 1, waiting_human: 1, failed: 0 },
  worker: { availability: "available", observed_at: "2026-09-04T14:00:00+08:00", deployments: [{ name: "automation-scan", availability: "ready", paused: false }], last_scan: { state: "completed", started_at: "2026-09-04T13:59:00+08:00" } },
  sources: { omnigent: { availability: "available", observed_at: "2026-09-04T14:00:00+08:00" }, prefect: { availability: "available", observed_at: "2026-09-04T14:00:00+08:00" }, team: { availability: "available", observed_at: "2026-09-04T14:00:00+08:00" } },
  projects: [{ project: "algorithm_practice", session_ready: true, enabled: true, max_concurrency: 1, default_runner_ref: "runner-main", revision: 4, workspace: { project: "algorithm_practice", machine_ref: "machine://core", workspace_ref: "workspace://fixture", workspace: "/srv/projects/algorithm_practice", root_fingerprint: "a".repeat(64), verification: "confirmed", lifecycle_state: "active", revision: 3 } }],
  runners: [{ runner_ref: "runner-main", name: "Primary Runner", machine_ref: "machine://core", hand: "claude-code", profile: null, agent_ref: "agent://founder", status: "enabled", availability: "ready", availability_reasons: [], max_concurrency: 2, active_count: 1, resolved_host_ref: "host://core", resolved_agent_harness: "claude-code", revision: 4 }],
  team: { profiles: [{ name: "operator", hand: "claude-code", project: "one-creator", description: "维护运行链路" }], hands: [{ name: "claude-code", display: "Claude Code", harnesses: ["claude-code"] }] },
  resources: { agents: [{ ref: "agent://founder", name: "Founder Agent", harness: "claude-code", registered: true, routable: true, active: true }], hosts: [{ ref: "host://core", name: "Core Host", status: "online", online: true, active_sessions: 1, waiting_human: 1 }], harnesses: [{ ref: "harness://claude-code", label: "Claude Code", auth: "account" }] },
  sessions: [{ ref: "session-m9", title: "DP 状态定义现场", status: "running", category: "running", agent_ref: "agent://founder", agent_name: "Claude Code", harness: "claude-code", host_ref: "host://core", machine_ref: "machine://singapore-2", machine_name: "Singapore 2", workspace_ref: "workspace://algorithm-practice", workspace_name: "algorithm_practice", runner_online: true, host_online: true, pending_elicitations: 0, updated_at: 1_788_500_000, context: { kind: "task", project: "algorithm_practice", task_id: "305", origin: "manual_created" }, binding: { binding_id: "tsb_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", project: "algorithm_practice", task_id: "305", origin: "manual_created", runner_ref: "runner-main" }, attempt: { attempt_id: "pat_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", prefect_flow_run_ref: "prefect:1", runner_ref: "runner-main", resolved_hand: "claude-code", resolved_machine_ref: "machine://core" } }, { ref: "session-waiting", title: "等待范围确认", status: "waiting", category: "waiting_human", agent_ref: "agent://pi", agent_name: "pi-native-ui", harness: "pi", host_ref: "host://beijing", machine_ref: "machine://beijing-public-host", machine_name: "Beijing", workspace_ref: null, workspace_name: null, runner_online: true, host_online: true, pending_elicitations: 1, updated_at: 1_788_499_000, context: { kind: "temporary", project: null, task_id: null, origin: "manual" }, binding: null, attempt: null }],
};

export const m9RuntimeOnboardingFixture = {
  schema_version: "oc.runtime-onboarding/1",
  inventory_scope: "oc_configured_provider",
  availability: "available",
  observed_at: "2026-09-05T07:45:00Z",
  owner_ref: "principal://e2e",
  hosts: [
    { ref: "host://core", name: "Singapore 2", online: true, status: "online", observed_at: "2026-09-05T07:45:00Z", machine_ref: "machine://singapore-2", checks: [{ harness: "claude-code", state: "ready", usable: true }, { harness: "codex", state: "needs-auth", usable: false }] },
    { ref: "host://beijing", name: "Beijing", online: true, status: "online", observed_at: "2026-09-05T07:45:00Z", machine_ref: "machine://beijing-public-host", checks: [{ harness: "pi", state: "ready", usable: true }] },
  ],
  machines: [
    { machine_ref: "machine://singapore-2", label: "Singapore 2", last_seen: "2026-09-05T07:45:00Z", resident_state: "enabled", host_ref: "host://core", online: true, enable_prompt: null, enable_command: null },
    { machine_ref: "machine://beijing-public-host", label: "Beijing", last_seen: "2026-09-05T07:45:00Z", resident_state: "enabled", host_ref: "host://beijing", online: true, enable_prompt: null, enable_command: null },
    { machine_ref: "machine://new-studio", label: "New Studio", last_seen: null, resident_state: "not-enabled", host_ref: null, online: null, enable_prompt: "请为 New Studio 启用 OC 常驻执行", enable_command: "oc runtime connect --machine machine://new-studio" },
  ],
  setup: { bootstrap_command: "curl -fsSL https://oc.example.test/oc | bash", windows_claude_command: null, connect_command: "oc connect --server https://runtime.example.test", provider_url: "https://runtime.example.test", managed_agent_launchers: [] },
} as const;

export const m9AgentCenterFixture = {
  schema_version: "oc.agent-center/1",
  observed_at: m9RuntimeCenterFixture.observed_at,
  runtime: m9RuntimeCenterFixture,
  connections: m9RuntimeOnboardingFixture,
} as const;

const m9KnowledgeRun = {
  schema_version: "oc.reconciliation-view/1", run_ref: `rrun_${"1".repeat(32)}`,
  owner_ref: "principal://e2e", binding_ref: null, idempotency_key: "fixture-request",
  selector: { kind: "session", session_ref: "session-m9" },
  scope: { coverage: "uncovered", max_sessions: 20, max_items_per_session: 100, kinds: ["human", "assistant"] },
  target_policy: { project_ref: "project://algorithm_practice", team_candidate: null, schedule_candidate: null },
  state: "awaiting_review", revision: 2,
  source_summary: [{ source_ref: "session://omnigent/session-m9", title: "DP 状态定义现场", candidate_items: 2 }],
  candidate_coverage: { "session://omnigent/session-m9": ["evidence-1", "evidence-2"] },
  plan_digest: "a".repeat(64), allowed_decisions: ["approve_exact", "dismiss", "request_changes", "abort"], receipts: [],
  created_at: "2026-11-05T08:00:00Z", updated_at: "2026-11-05T08:00:01Z",
  plan: { schema_version: "oc.reconcile-plan/1", plan_ref: `rplan_${"2".repeat(32)}`,
    run_ref: `rrun_${"1".repeat(32)}`, plan_digest: "a".repeat(64), created_at: "2026-11-05T08:00:01Z",
    candidate_coverage: { "session://omnigent/session-m9": ["evidence-1", "evidence-2"] },
    operations: [{ operation_id: `rop_${"3".repeat(32)}`, owner: "project", action: "write_project_context",
      target_ref: `project://algorithm_practice/context/resources/agent-context/rrun_${"1".repeat(32)}.md`,
      payload: {}, evidence_refs: ["evidence-1", "evidence-2"], reason: "沉淀明确选择的 Agent 上下文" }] },
} as const;

export const m9AgentKnowledgeFixture = {
  schema_version: "oc.agent-knowledge/1", observed_at: "2026-11-05T08:00:00Z", availability: "available",
  agents: [{ provider: "omnigent", ref: "agent://founder", name: "Founder Agent" }],
  sources: [{ source_ref: "session://omnigent/session-m9", session_ref: "session-m9",
    agent_ref: "agent://founder", agent_name: "Founder Agent", title: "DP 状态定义现场", status: "idle",
    updated_at: 1788500000, observed_at: "2026-11-05T08:00:00Z", coverage: null }],
  projects: [{ slug: "algorithm_practice", title: "algorithm_practice" }], bindings: [], runs: [],
} as const;

export async function mockM9WorkbenchApi(page: Page) {
  let knowledgeRun: Record<string, unknown> | null = null;
  await page.route("**/api/agent-knowledge?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ...m9AgentKnowledgeFixture, runs: knowledgeRun ? [knowledgeRun] : [],
  }) }));
  await page.route("**/api/agent-knowledge/reconciliations", (route) => {
    knowledgeRun = structuredClone(m9KnowledgeRun) as unknown as Record<string, unknown>;
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(knowledgeRun) });
  });
  await page.route("**/api/agent-knowledge/runs/**", (route) => {
    if (!knowledgeRun) knowledgeRun = structuredClone(m9KnowledgeRun) as unknown as Record<string, unknown>;
    if (route.request().url().endsWith("/decision")) {
      knowledgeRun = { ...knowledgeRun, state: "finalized", revision: 3, allowed_decisions: [],
        receipts: [{ operation_id: `rop_${"3".repeat(32)}`, outcome: "ok", result: { ref: "project://algorithm_practice/context/resources/agent-context/update.md" } }] };
    }
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(knowledgeRun) });
  });
  await page.route("**/api/agent-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(m9AgentCenterFixture) }));
  await page.route("**/api/runtime-center?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(m9RuntimeCenterFixture) }));
  await page.route("**/api/projects/*/automation-readiness", (route) => {
    const project = new URL(route.request().url()).pathname.split("/")[3] ?? "";
    const policy = m9RuntimeCenterFixture.projects.find((row) => row.project === project)
      ?? { project, session_ready: false, enabled: false, max_concurrency: 1, default_runner_ref: null, revision: 0, workspace: null };
    const runner = m9RuntimeCenterFixture.runners.find((row) => row.runner_ref === policy.default_runner_ref) ?? null;
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.project-automation-readiness/1", observed_at: m9RuntimeCenterFixture.observed_at,
      project, policy, runner, ready: Boolean(policy.enabled && runner?.availability === "ready"),
    }) });
  });
  await page.route("**/api/runtime/workspaces?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    count: 2, next_cursor: null, workspaces: [{ workspace_ref: "workspace://fixture", machine_ref: "machine://core",
      workspace: "/srv/projects/algorithm_practice", project: "algorithm_practice", verification: "bound", lifecycle_state: "active", availability: "available", eligible: true,
      observed_by: "oc-agent", revision: 1, first_seen_at: "2026-09-04T13:00:00+08:00", last_seen_at: "2026-09-04T14:00:00+08:00" },
    { workspace_ref: "workspace://fixture-alt", machine_ref: "machine://beijing",
      workspace: "/home/deploy/algorithm_practice", project: "algorithm_practice", verification: "bound", lifecycle_state: "active", availability: "available", eligible: true,
      observed_by: "oc-agent", revision: 1, first_seen_at: "2026-09-04T13:00:00+08:00", last_seen_at: "2026-09-04T14:00:00+08:00" }],
  }) }));
  await page.route("**/api/runtime/project-sessions", (route) => route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.project-session-start/1", deduped: false,
    session: { ref: "project-session-new", title: null, status: "idle" },
    context: { kind: "project", project: "algorithm_practice", task_id: null,
      workspace_ref: "workspace://fixture", machine_ref: "machine://core", agent_ref: "agent://founder" },
  }) }));
  await page.route("**/api/runtime/sessions/*/archive", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, audit: { receipt_id: "m9-session-archive" } }) }));
  await page.route("**/api/runtime/runners/**", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, audit: { receipt_id: "m9-runner-write" } }) }));
  await page.route("**/api/runtime/runners", (route) => route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, audit: { receipt_id: "m9-runner-create" } }) }));
  await page.route("**/api/projects/*/automation", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, audit: { receipt_id: "m9-automation-write" } }) }));
  await page.route("https://runtime.example.test/**", (route) => route.fulfill({ contentType: "text/html", body: "<!doctype html><html><head><meta charset=\"utf-8\"></head><body><main><h1>Omnigent Provider Fixture</h1><nav>Terminal · Files · Transcript · Diff</nav><button>Download artifact</button></main></body></html>" }));
}

export async function mockM6TodayApi(page: Page) {
  const identity = "msg_0123456789abcdef01234567";
  const message = {
    schema: "oc.message/1", message_id: identity, ref: `message://${identity}`,
    recipient_ref: "principal://e2e", producer_id: "operations.health",
    source_event_key: "fixture-health", message_type: "operations.component.red",
    kind: "action_required", priority: "high", summary: "决定是否调整动态规划训练配比",
    instruction: "核对三道题的状态定义耗时，再记录判断。",
    subject_refs: ["project://algorithm_practice"], evidence_refs: ["project-intent://algorithm_practice/assumption-1"],
    completion_policy: "source", state: "open", occurred_at: "2026-09-01T20:30:00+08:00",
    received_at: "2026-09-01T20:30:01+08:00", resolved_at: null, withdrawn_at: null,
    withdraw_reason: null, revision: 1, payload_digest: "a".repeat(64),
  } as const;
  let disposition: Record<string, unknown> | null = null;
  await page.route("**/api/notifications/capabilities", (route) => route.fulfill({ json: { ok: true, configured: false, public_key: "", minimum_severities: ["high", "critical"] } }));
  await page.route("**/api/notifications/subscriptions", (route) => route.fulfill({ json: { ok: true, subscriptions: [] } }));
  await page.route("**/api/resident/connections", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema: "oc.resident-connections-page/1", observed_at: "2026-09-06T09:30:00+08:00", partial: false, sources: [],
    providers: [{ ref: "resident-provider://hermes", kind: "hermes", display_name: "Hermes", state: "ready", control_mode: "api-managed", offers: ["automation.schedule", "connection.inbound", "connection.application", "connection.outbound"], supported_actions: ["read", "manage-automations"], observed_at: "2026-09-06T09:30:00+08:00", freshness: { state: "fresh", ttl_seconds: 60 } }],
    connections: [
      { ref: "resident-connection://hermes/lark-ingress", provider_ref: "resident-provider://hermes", name: "飞书群消息", kind: "connector", direction: "inbound", state: "declared", description: "通过飞书长连接接收群消息。", implementation: "LangBot", evidence: "本地声明存在；运行健康由系统页观测", detail_code: "", observed_at: "2026-09-06T09:30:00+08:00", control_mode: "api-managed", supported_actions: ["read"], freshness: { state: "fresh" } },
      { ref: "resident-connection://hermes/feed-ingress", provider_ref: "resident-provider://hermes", name: "新闻与订阅源", kind: "connector", direction: "inbound", state: "declared", description: "周期采集异构新闻和订阅源。", implementation: "RSSHub", evidence: "本地声明存在；运行健康由系统页观测", detail_code: "", observed_at: "2026-09-06T09:30:00+08:00", control_mode: "api-managed", supported_actions: ["read"], freshness: { state: "fresh" } },
      { ref: "resident-connection://hermes/oc-app", provider_ref: "resident-provider://hermes", name: "OC App · Contexture", kind: "tool-plane", direction: "internal", state: "connected", description: "访问 One-Creator 权威业务对象。", implementation: "OC MCP", evidence: "Resident tool plane: ready", detail_code: "", observed_at: "2026-09-06T09:30:00+08:00", control_mode: "api-managed", supported_actions: ["read"], freshness: { state: "fresh" } },
      { ref: "resident-connection://hermes/lark-outgress", provider_ref: "resident-provider://hermes", name: "飞书回复与通知", kind: "connector", direction: "outbound", state: "declared", description: "消费 Information Outbox。", implementation: "Feishu OpenAPI", evidence: "本地声明存在；运行健康由系统页观测", detail_code: "", observed_at: "2026-09-06T09:30:00+08:00", control_mode: "api-managed", supported_actions: ["read"], freshness: { state: "fresh" } },
    ],
  }) }));
  await page.route("**/api/information", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ok: true, schema: "oc.information-overview/1", observed_at: "2026-09-06T09:30:00+08:00",
    owner: "information", provider: "information-hermes", officer: "info-interaction-officer",
    stages: ["received", "enriched", "triaged", "actioned", "delivered", "archived", "failed"],
    counts: { received: 0, enriched: 0, triaged: 1, actioned: 0, delivered: 0, archived: 0, failed: 0 },
    events: [{ schema: "oc.information-event/1", event_id: "info_fixture", source: "lark", source_event_id: "om_fixture", kind: "message", stage: "triaged", priority: "p1", occurred_at: "2026-09-06T09:25:00+08:00", received_at: "2026-09-06T09:25:02+08:00", updated_at: "2026-09-06T09:26:00+08:00", payload: { text: "请核对今天的外部信息摘要" }, triage: { decision: "digest", summary: "外部信息摘要等待确认", action_ref: "", decided_by: "info-interaction-officer" }, history: [{ stage: "received", at: "2026-09-06T09:25:02+08:00" }, { stage: "triaged", at: "2026-09-06T09:26:00+08:00" }] }],
    processor: { status: "configured", detail: "独立 Information Hermes 环境", instance_id: "information", role: "info-interaction-officer" },
    source: { ok: true, state: "ready" },
  }) }));
  await page.route("**/api/information/process", (route) => route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, event_id: "info_fixture", run: { run_id: "run_information_fixture", status: "queued" } }) }));
  await page.route("**/api/overview", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    assembled_at: "2026-09-01T21:00:00+08:00",
    focus: { mainline: "先解除算法训练的真实瓶颈", weekly: ["记录四段耗时", "完成三次复盘"], notdoing: ["盲目增加题量"] },
    sources: { focus: { ok: true, state: "ok" }, projects: { ok: true, state: "ok" }, infra: { ok: true, state: "ok" } },
  }) }));
  await page.route("**/api/messages/*/*", async (route) => {
    const request = route.request();
    const operation = /\/(read|snooze|acknowledge)$/.exec(new URL(request.url()).pathname)?.[1];
    if (request.method() === "POST" && operation) {
      disposition = { schema: "oc.message-disposition/1", message_ref: message.ref,
        principal_ref: message.recipient_ref, read_at: "2026-09-01T21:00:00+08:00",
        snoozed_until: operation === "snooze" ? "2026-09-01T23:00:00+08:00" : null,
        acknowledged_at: null, updated_at: "2026-09-01T21:00:00+08:00", revision: 1 };
      return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true,
        schema: "oc.message-view/1", changed: true, replayed: false, receipt_ref: "message-receipt://fixture",
        message, disposition, effective_disposition: operation === "snooze" ? "snoozed" : "read",
        observed_at: "2026-09-01T21:00:00+08:00" }) });
    }
    return route.fallback();
  });
  await page.route("**/api/messages?*", async (route) => {
    const view = { schema: "oc.message-view/1", message, disposition,
      effective_disposition: disposition ? "read" : "unread", observed_at: "2026-09-01T21:00:00+08:00" };
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true,
      schema: "oc.message-page/1", messages: [view], next_cursor: null,
      source: { ok: true, state: "ready", owner: "message" } }) });
  });
}

export async function mockM6KnowledgeSystemApi(page: Page) {
  const hands = [{ label: "studio-mac", engine: "codex", issued_at: "2026-09-01T10:00:00+08:00", last_seen: "2026-09-01T20:50:00+08:00", revoked: false }];
  await page.route("**/api/my-permissions", (route) => route.fulfill({ json: {
    ok: true, tenant_id: "oc", principal_id: "e2e", tenant_role: "owner",
    capabilities: ["account.manage", "assistant.use", "runtime.workbench"],
    access_revision: 1, permission_revision: 1,
    memberships: [{ scope_kind: "tenant", scope_ref: "tenant://oc", role: "owner", revision: 1 }],
  } }));
  await page.route("**/api/notebook", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T21:05:00+08:00",
    notebook: [
      { name: "daily/2026-09-01.md", ref: "notebook://daily/2026-09-01.md", bytes: 31 },
      { name: "inbox/dp-review.md", ref: "notebook://inbox/dp-review.md", bytes: 54 },
    ],
    sources: { notebook: { ok: true, state: "ok" } },
  }) }));
  await page.route("**/api/notebook/read?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path");
    const content = path === "inbox/dp-review.md" ? "原始复盘：先写状态含义，再推转移。" : "今日记录：完成 M6 工作面。";
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      file: path, content, ref: `notebook://${path}`, bytes: content.length, returned_bytes: content.length, truncated: false,
    }) });
  });
  await page.route("**/api/runtime/connection-setup", (route) => route.fulfill({ json: {
    bootstrap_command: "curl -fsSL https://oc.example.test/oc | bash",
    windows_claude_command: "irm 'https://oc.example.test/oc.ps1' | iex",
    connect_command: "oc connect --server https://runtime.example.test",
    provider_url: "https://runtime.example.test/", can_open_workbench: true, sso_enabled: true,
    managed_agent_launchers: [
      { agent: "pi", label: "Pi", command: "oc agent pi", resume_command: "oc agent pi --resume" },
      { agent: "codex", label: "Codex", command: "oc agent codex", resume_command: "oc agent codex --resume" },
      { agent: "claude", label: "Claude", command: "oc agent claude", resume_command: "oc agent claude --resume" },
    ],
  } }));
  await page.route("**/api/runtime/onboarding", (route) => route.fulfill({ json: {
    schema_version: "oc.runtime-onboarding/1", inventory_scope: "oc_configured_provider", availability: "available",
    observed_at: "2026-09-05T07:45:00Z", owner_ref: "principal://e2e", hosts: [
      { ref: "host-sg", name: "Singapore 2", online: true, status: "online", observed_at: "2026-09-05T07:45:00Z", machine_ref: "machine://singapore-2", checks: [{ harness: "pi", state: "ready", usable: true }, { harness: "codex", state: "needs-auth", usable: false }] },
      { ref: "host-bj", name: "Beijing", online: true, status: "online", observed_at: "2026-09-05T07:45:00Z", machine_ref: "machine://beijing-public-host", checks: [{ harness: "pi", state: "ready", usable: true }] },
    ],
    machines: [
      { machine_ref: "machine://singapore-2", label: "Singapore 2", last_seen: "2026-09-05T07:45:00Z", resident_state: "enabled", host_ref: "host-sg", online: true, enable_prompt: null, enable_command: null },
      { machine_ref: "machine://beijing-public-host", label: "Beijing", last_seen: "2026-09-05T07:45:00Z", resident_state: "enabled", host_ref: "host-bj", online: true, enable_prompt: null, enable_command: null },
    ],
    setup: { bootstrap_command: "curl -fsSL https://oc.example.test/oc | bash",
      windows_claude_command: "irm 'https://oc.example.test/oc.ps1' | iex",
      connect_command: "oc connect --server https://runtime.example.test",
      provider_url: "https://runtime.example.test",
      managed_agent_launchers: [
        { agent: "pi", label: "Pi", command: "oc agent pi", resume_command: "oc agent pi --resume" },
        { agent: "codex", label: "Codex", command: "oc agent codex", resume_command: "oc agent codex --resume" },
        { agent: "claude", label: "Claude", command: "oc agent claude", resume_command: "oc agent claude --resume" },
      ] },
  } }));
  await page.route("**/api/hands", async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { label: string; engine: string };
      hands.push({ label: body.label, engine: body.engine, issued_at: "2026-09-01T21:06:00+08:00", last_seen: "", revoked: false });
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, label: body.label, engine: body.engine, install_command: "curl -fsSL https://example.test/oc | OC_TOKEN=fixture-secret sh", token_shown_once: true }) });
    }
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ hands }) });
  });
  await page.route("**/api/hands/*", (route) => {
    const label = decodeURIComponent(new URL(route.request().url()).pathname.split("/").at(-1) ?? "");
    const hand = hands.find((item) => item.label === label); if (hand) hand.revoked = true;
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, note: "已撤销；最多 60 秒完全失效。" }) });
  });
  await page.route("**/api/system/status", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T21:05:00+08:00",
    sources: { memory: { ok: true, state: "ok", fetched_at: "2026-09-01T21:05:00+08:00" }, runner: { ok: false, state: "unavailable", detail: "runner authority unreachable", fetched_at: null } },
    storage: { available: true, stale: true, generated_at: "2026-09-01T20:00:00+08:00", age_seconds: 3900, ok: false, items: { beijing: { available: true, ok: false, metrics: { mount_ok: true, usage_percent: 94 }, target_ref: "infra://storage/beijing" }, archive: { available: false, ok: null, metrics: {} } }, summary: { total: 2, healthy: 0, unhealthy: 1, unavailable: 1 } },
  }) }));
  await page.route("**/api/system/external-tools", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema: "oc.external-tools/1", observed_at: "2026-09-01T21:05:00+08:00", source: { ok: true, state: "ok" }, count: 2,
    external_tools: [
      { binding_id: "a-win", target: "a-win", route: "/bindings/a-win", role_ref: "team/windows-vps-operation/windows-ui", state: "ready", declared_tool_count: 19, contract_digest: "sha256:declared", observed_tool_count: 19, observed_digest: "sha256:observed", last_initialized: "2026-09-01T21:04:00+08:00", last_success: "2026-09-01T21:04:30+08:00", last_failure: null, error: null, next_retry: null, deployed_unit_ref: "deployed-unit://core/agentgateway" },
      { binding_id: "a-cu", target: "a-cu", route: "/bindings/a-cu", role_ref: "team/windows-vps-operation/computer-use", state: "unavailable", declared_tool_count: 9, contract_digest: "sha256:declared", observed_tool_count: null, observed_digest: null, last_initialized: null, last_success: null, last_failure: "2026-09-01T21:04:20+08:00", error: "target unavailable", next_retry: "2026-09-01T21:05:20+08:00", deployed_unit_ref: "deployed-unit://core/agentgateway" },
    ],
  }) }));
}

export async function mockM7AssistantApi(page: Page) {
  let turnStarted = false;
  const provider = { ref: "resident-provider://hermes", kind: "hermes", display_name: "Hermes", state: "ready", control_mode: "api-managed", offers: ["automation.schedule"], supported_actions: ["read", "manage-automations"], observed_at: "2026-09-04T12:00:00+08:00", freshness: { state: "fresh", ttl_seconds: 60 } };
  const jobs = [{ ref: "resident-automation://hermes/daily-review", provider_ref: provider.ref, name: "每日复盘", state: "enabled", enabled: true, trigger: { type: "schedule", expression: "0 21 * * *", display: "每天 21:00" }, instruction_available: true, next_run_at: "2026-09-04T21:00:00+08:00", last_run_at: "2026-09-03T21:00:00+08:00", last_status: "completed", revision: "rev-daily", control_mode: "api-managed", supported_actions: ["read", "update", "pause", "resume", "delete", "start-run"], observed_at: "2026-09-04T12:00:00+08:00", freshness: { state: "fresh", ttl_seconds: 60 } }];
  const completedMessages = [
    { id: 1, role: "user", content: "请给出当前判断" },
    { id: 2, role: "assistant", content: "先验证流式链路，", reasoning_content: "先从 OC 的 Contexture 入口发现与任务相关的权威上下文。", tool_calls: [{ id: "tool-discover", call_id: "tool-discover", function: { name: "mcp_oc_app_contexture_discover", arguments: JSON.stringify({ query: "当前系统有什么任务" }) } }] },
    { id: 3, role: "tool", tool_call_id: "tool-discover", tool_name: "mcp_oc_app_contexture_discover", content: "project → tasks" },
    { id: 4, role: "assistant", content: "", tool_calls: [{ id: "tool-open", call_id: "tool-open", function: { name: "mcp_oc_app_contexture_open", arguments: JSON.stringify({ ref: "project://one-creator/tasks" }) } }] },
    { id: 5, role: "tool", tool_call_id: "tool-open", tool_name: "mcp_oc_app_contexture_open", content: "task index" },
    { id: 6, role: "assistant", content: "", tool_calls: [{ id: "tool-invoke", call_id: "tool-invoke", function: { name: "mcp_oc_app_contexture_invoke_read_only", arguments: JSON.stringify({ ref: "task://active" }) } }] },
    { id: 7, role: "tool", tool_call_id: "tool-invoke", tool_name: "mcp_oc_app_contexture_invoke_read_only", content: "evidence-bound" },
    { id: 8, role: "assistant", content: "再触发自动化。" },
  ];
  await page.route("**/api/speech/capabilities", (route) => route.fulfill({ json: { ok: true, configured: true, provider: "fake", transcription_model: "fake-stt", tts_model: "fake-tts", default_voice: "test", max_audio_bytes: 10485760, max_text_chars: 4096, media_types: ["audio/mp4", "audio/webm"] } }));
  await page.route("**/api/speech/transcriptions?*", (route) => route.fulfill({ json: { ok: true, text: "来自语音的可编辑文字", language: "zh" } }));
  await page.route("**/api/speech/synthesis", (route) => route.fulfill({ status: 200, contentType: "audio/aac", body: "fixture-audio" }));
  await page.route("**/api/assistant/sessions", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, sessions: { object: "list", data: [{ id: "session-m7", title: "M7 验证会话", preview: "核对流式回复和来源", updated_at: "2026-09-04T12:00:00+08:00" }, { id: "session-before-holiday", title: "假期前的最后工作", preview: "继续完成移动端体验", updated_at: "2026-08-21T18:30:00+08:00" }] } }) }));
  await page.route("**/api/notebook-assistant/sessions", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, sessions: { object: "list", data: [] } }) }));
  await page.route("**/api/assistant/sessions/session-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, session: { session: { id: "session-m7", messages: turnStarted ? completedMessages : [{ role: "system", content: "INTERNAL_SYSTEM_PROMPT_MUST_NOT_RENDER_AS_USER" }, { role: "user", content: "已有问题" }, { role: "tool", content: "INTERNAL_CONTEXTURE_RESULT_MUST_NOT_RENDER_AS_USER" }, { role: "assistant", content: "已有回答保留在原生 Session。" }] } } }) }));
  await page.route("**/api/assistant/sessions/session-before-holiday", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, session: { session: { id: "session-before-holiday", messages: [{ role: "user", content: "假期前做到哪里了？" }, { role: "assistant", content: "移动端最近聊天还需要补齐。" }] } } }) }));
  await page.route("**/api/assistant/turns", async (route) => { turnStarted = true; return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "running", last_event_id: null }) }); });
  await page.route("**/api/assistant/runs/run-m7/events*", (route) => route.fulfill({ contentType: "text/event-stream", headers: { "cache-control": "no-store", "x-accel-buffering": "no" }, body: [
    { event: "reasoning.available", event_id: "run-m7:1", payload: { text: "先从 OC 的 Contexture 入口发现与任务相关的权威上下文。" } },
    { event: "message.delta", event_id: "run-m7:2", payload: { delta: "先验证流式链路，" } },
    { event: "tool.started", event_id: "run-m7:3", payload: { toolCallId: "tool-discover", name: "mcp_oc_app_contexture_discover", arguments: { query: "当前系统有什么任务" }, arguments_chars: 112, arguments_truncated: true } },
    { event: "tool.completed", event_id: "run-m7:4", payload: { toolCallId: "tool-discover", name: "mcp_oc_app_contexture_discover", status: "completed", output: "project → tasks", output_chars: 840, output_truncated: true } },
    { event: "tool.started", event_id: "run-m7:5", payload: { call_id: "tool-open", name: "mcp_oc_app_contexture_open", arguments: { ref: "project://one-creator/tasks" } } },
    { event: "tool.done", event_id: "run-m7:6", payload: { call_id: "tool-open", name: "mcp_oc_app_contexture_open", status: "completed", output: "task index" } },
    { event: "tool.started", event_id: "run-m7:7", payload: { tool_call_id: "tool-invoke", name: "mcp_oc_app_contexture_invoke_read_only", arguments: { ref: "task://active" } } },
    { event: "tool.completed", event_id: "run-m7:8", payload: { tool_call_id: "tool-invoke", name: "mcp_oc_app_contexture_invoke_read_only", status: "completed", output: "evidence-bound" } },
    { event: "message.delta", event_id: "run-m7:9", payload: { delta: "再触发自动化。" } },
    { event: "usage.final", event_id: "run-m7:10", payload: { total_tokens: 1250 } },
    { event: "run.completed", event_id: "run-m7:11", payload: { output: "先验证流式链路，再触发自动化。" } },
  ].map((event) => `data: ${JSON.stringify(event)}\n\n`).join("") }));
  await page.route("**/api/assistant/runs/run-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "completed", last_event_id: "run-m7:11" }) }));
  await page.route("**/api/assistant/runs/run-m7/*", (route) => route.request().url().includes("/events") ? route.fallback() : route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) }));
  await page.route("**/api/resident/automations", (route) => route.fulfill({ json: { schema: "oc.resident-automation-page/1", observed_at: "2026-09-04T12:00:00+08:00", providers: [provider], automations: jobs, partial: false, sources: [] } }));
  await page.route("**/api/resident/automation?*", (route) => { const ref = new URL(route.request().url()).searchParams.get("ref"); const job = jobs.find((item) => item.ref === ref) ?? jobs[0]!; return route.fulfill({ json: { ...job, instruction: job.name === "每日复盘" ? "复盘今日事实、判断和下一步。" : "总结本周判断与证据。", instruction_kind: "agent", context_refs: ["project://one-creator"], output_policy: { mode: "local" }, runtime_overrides: { skills: ["reflection"] }, last_error: null } }); });
  await page.route("**/api/resident/automation-runs?*", (route) => route.fulfill({ json: { schema: "oc.resident-runs/1", automation_ref: jobs[0]!.ref, runs: [{ ref: "resident-run://hermes/daily-review/2026-09-03_210000.md", automation_ref: jobs[0]!.ref, provider_ref: provider.ref, state: "succeeded", observed_at: 1788430800, summary: "", size: 640, usage: { total_tokens: 1250, model: "codex" }, output_available: true, outputs: [{ ref: "primary", kind: "text" }], supported_actions: ["read-output"], freshness: { state: "fresh" } }], total: 1, next_cursor: null } }));
  await page.route("**/api/resident/automation-run-output?*", (route) => route.fulfill({ json: { run_ref: "resident-run://hermes/daily-review/2026-09-03_210000.md", content: "运行结论：M6 已完成，开始 M7。", truncated: false, usage: { total_tokens: 1250 } } }));
  await page.route("**/api/resident/automation/action", async (route) => { const body = route.request().postDataJSON() as { action: string; name?: string; schedule?: string }; let ref = jobs[0]!.ref; if (body.action === "create") { ref = "resident-automation://hermes/new-job"; jobs.push({ ...jobs[0]!, ref, name: body.name || "新自动化", trigger: { type: "schedule", expression: body.schedule || "@daily", display: body.schedule || "@daily" }, revision: "rev-new" }); } return route.fulfill({ json: { ok: true, state: body.action === "start" ? "running" : null, automation_ref: ref, audit: { state: "recorded", receipt_id: `resident-${body.action}`, ref: { label: "resident receipt", href: "records://resident" } } } }); });
}
