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
      principal: { kind: "founder", id: "e2e" },
    }),
  }));
}

export const m5ProjectFixture = {
  slug: "algorithm_practice", title: "algorithm_practice", category: "knowledge", area: "learning",
  substrate: "t2", description: "建立可复盘的算法训练闭环。", division: "product", exposure: "private",
  board: "algorithm", running: 1, blocked: 1, ready: 2, goals: ["algorithm-fluency"],
  attention: { severity: "high", note: "DP 状态定义仍是当前训练瓶颈" },
  project_intent: {
    project_ref: "project:algorithm_practice", fingerprint: "intent-fixture", root_intents: ["project-intent://algorithm_practice/intent-1"], errors: [],
    nodes: [
      { ref: "project-intent://algorithm_practice/intent-1", kind: "intent", state: "accepted", title: "形成稳定的算法推导能力", refinement_mode: "all" },
      { ref: "project-intent://algorithm_practice/assumption-1", kind: "assumption", state: "proposed", title: "瓶颈主要发生在状态定义", truth: "unknown" },
    ],
    edges: [{ source: "project-intent://algorithm_practice/intent-1", relation: "refined_by", target: "project-intent://algorithm_practice/assumption-1" }],
  },
  memory_ref: { label: "projects/algorithm_practice/memory.md", href: "memory://project/algorithm_practice" },
  memory_refs: [{ label: "projects/algorithm_practice/memory.md", href: "memory://project/algorithm_practice" }],
  instances: [{ kind: "card", name: "Task #305", state: "blocked", detail: "DP 状态定义复盘" }],
};

export const m5SpacePageFixture = {
  observed_at: "2026-09-01T20:10:00+08:00",
  areas: [{ slug: "learning", title: "学习", why: "持续建立可迁移能力", standard: "每周形成可验证进展", budget: 25,
    actual_share: 28, mismatch: 3, level: "ok", basis: "cards-only", status: "active", objects: ["Practice"], objects_backed: true,
    goals: ["algorithm-fluency"], projects: ["algorithm_practice"] }],
  goals: [{ slug: "algorithm-fluency", title: "算法推导流畅度", why: "把解题从偶然灵感变成可复用推导。", area: "learning",
    horizon: "2026-Q4", success: ["独立完成 20 道动态规划题", "每道题记录四段耗时"], horizon_expired: false,
    status: "active", projects: ["algorithm_practice"] }],
  projects: [{ key: "learning", label: "学习", projects: [m5ProjectFixture] }],
  team: { roles: 1, divisions: [{ key: "product", label: "产品", count: 1 }] }, infra: [], infra_findings: [],
  sources: { projects: { ok: true, state: "ok", fetched_at: "2026-09-01T20:10:00+08:00" }, memory: { ok: true, state: "ok" } },
};

export async function mockM5Api(page: Page) {
  await page.route("**/api/space", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(m5SpacePageFixture) }));
  await page.route("**/api/space/project/algorithm_practice", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...m5SpacePageFixture, messages: [] }) }));
  await page.route("**/api/space/goal/algorithm-fluency", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...m5SpacePageFixture, messages: [] }) }));
  await page.route("**/api/memory/read?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ref: "memory://project/algorithm_practice", content: "# 训练判断\n\n三次卡顿都发生在状态定义阶段。", bytes: 54, size: 54, truncated: false,
  }) }));
  await page.route("**/api/project-intent/read?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ref: "project-intent://algorithm_practice/assumption-1", content: "记录状态选择、转移推导、实现和调试四段耗时。", bytes: 52, size: 52, truncated: false,
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T20:11:00+08:00", project: "algorithm_practice", board: "algorithm",
    tasks: [{ id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: [], root_task_id: null,
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" }],
    graph: { root_id: "305", cards: [], links: [], truncated: false },
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks/305/execution", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.task-execution/2", observed_at: "2026-09-01T20:11:00+08:00", partial: false,
    task: { id: "305", ref: "task://algorithm/305", project: "algorithm_practice", board: "algorithm", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: [], root_task_id: null,
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" },
    bindings: [], attempts: [{ attempt_id: "pat_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", prefect_flow_run_ref: "prefect:1", task_revision: "rev-305",
      task_session_binding_id: null, runner_ref: null, runner_revision: null, resolved_hand: "claude-code", resolved_machine_ref: null,
      resolved_agent_ref: null, resolved_host_ref: null, control_mode: "automatic", control_revision: 1 }],
    resources: { availability: "available", agents: [{ ref: "agent://founder", name: "Founder Agent", harness: "claude-code" }], hosts: [] },
  }) }));
  await page.route("**/api/projects/algorithm_practice/tasks/305/session-candidates", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ sessions: [] }) }));
}

export async function mockM6TodayApi(page: Page) {
  const marks: Record<string, { state: "done" | "snoozed" }> = {};
  await page.route("**/api/overview", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    assembled_at: "2026-09-01T21:00:00+08:00",
    focus: { mainline: "先解除算法训练的真实瓶颈", weekly: ["记录四段耗时", "完成三次复盘"], notdoing: ["盲目增加题量"] },
    messages: [
      { id: "decision-dp", severity: "high", group: "decision", summary: "决定是否调整动态规划训练配比",
        evidence_ref: { label: "Project Intent assumption", href: "project-intent://algorithm_practice/assumption-1" },
        action_ref: { label: "打开项目意图", href: "/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=intent" },
        guide: "核对三道题的状态定义耗时，再记录判断。", origin: { kind: "project", slug: "algorithm_practice", label: "algorithm_practice" } },
      { id: "infra-runner", severity: "info", group: "infra", summary: "一台 Runner 的新鲜度未知",
        evidence_ref: { label: "Runner health", href: "infra://runner/main" }, origin: { kind: "infra", slug: "runner", label: "Runner" } },
    ],
    sources: { focus: { ok: true, state: "ok" }, projects: { ok: true, state: "ok" }, infra: { ok: true, state: "ok" } },
  }) }));
  await page.route("**/api/triage", async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { operation: string; message_id: string; state?: "done" | "snoozed" };
      if (body.operation === "restore") delete marks[body.message_id];
      else if (body.state) marks[body.message_id] = { state: body.state };
    }
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, revision: Object.keys(marks).length + 1, marks }) });
  });
}
