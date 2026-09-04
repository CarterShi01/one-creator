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
      principal: { kind: "founder", id: "e2e", permissions: ["assistant.use", "schedule.manage"] },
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

export async function mockM6KnowledgeSystemApi(page: Page) {
  const hands = [{ label: "studio-mac", engine: "codex", issued_at: "2026-09-01T10:00:00+08:00", last_seen: "2026-09-01T20:50:00+08:00", revoked: false }];
  await page.route("**/api/knowledge", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T21:05:00+08:00",
    notebook: [{ name: "daily/2026-09-01.md" }, { name: "inbox/dp-review.md" }],
    memory: { global: [{ name: "global-notes.md", ref: "memory://global/global-notes.md", bytes: 840 }], projects: [{ name: "algorithm_practice", ref: "memory://project/algorithm_practice", bytes: 4280 }], current: null },
    sources: { notebook: { ok: true, state: "ok" }, memory: { ok: true, state: "ok" } },
  }) }));
  await page.route("**/api/memory/read?*", (route) => {
    const ref = new URL(route.request().url()).searchParams.get("ref");
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      ref, content: ref === "memory://project/algorithm_practice" ? "# 训练判断\n\n三次卡顿都发生在状态定义阶段。" : "# 全局判断\n\n优先保留可追溯的原始依据。", bytes: 54, size: 54, truncated: false,
    }) });
  });
  await page.route("**/api/notebook/read?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path");
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ file: path, content: path === "inbox/dp-review.md" ? "原始复盘：先写状态含义，再推转移。" : "今日记录：完成 M6 工作面。" }) });
  });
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
  await page.route("**/api/desk", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ observed_at: "2026-09-01T21:05:00+08:00", desk: { root_ref: "desk://", entries: [{ ref: "desk://inbox", name: "inbox", kind: "directory" }], truncated: false }, source: { ok: true, state: "ok" } }) }));
  await page.route("**/api/desk/stat?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, entry: { ref: `desk://${path}`, path, name: path.split("/").at(-1), kind: path === "inbox" ? "directory" : "file", size: path === "inbox" ? 0 : 42, etag: "fixture-etag" } }) });
  });
  await page.route("**/api/desk/list?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    const entries = path === "inbox" ? [{ ref: "desk://inbox/brief.txt", name: "brief.txt", kind: "file", size: 42, etag: "fixture-etag" }] : [{ ref: "desk://inbox", name: "inbox", kind: "directory", size: 0, etag: "fixture-dir" }];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, entries, count: entries.length, truncated: false }) });
  });
  await page.route("**/api/desk/read?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, file: { ref: "desk://inbox/brief.txt", name: "brief.txt", kind: "file", size: 42, etag: "fixture-etag", encoding: "utf-8", content: "Desk 原文：这是按需读取的工作文件。" } }) }));
  await page.route("**/api/desk/*", (route) => route.request().method() === "GET" ? route.fallback() : route.fulfill({ contentType: "application/json", body: JSON.stringify(route.request().url().endsWith("/trash") ? { ok: true, trash_id: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" } : { ok: true }) }));
  await page.route("**/api/system/status", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T21:05:00+08:00",
    sources: { memory: { ok: true, state: "ok", fetched_at: "2026-09-01T21:05:00+08:00" }, runner: { ok: false, state: "unavailable", detail: "runner authority unreachable", fetched_at: null } },
    storage: { available: true, stale: true, generated_at: "2026-09-01T20:00:00+08:00", age_seconds: 3900, ok: false, items: { beijing: { available: true, ok: false, metrics: { mount_ok: true, usage_percent: 94 }, target_ref: "infra://storage/beijing" }, archive: { available: false, ok: null, metrics: {} } }, summary: { total: 2, healthy: 0, unhealthy: 1, unavailable: 1 } },
  }) }));
}

export async function mockM7AssistantApi(page: Page) {
  let turnStarted = false;
  const jobs = [{ id: "daily-review", name: "每日复盘", schedule: "0 21 * * *", schedule_display: "每天 21:00", enabled: true, state: "idle", next_run_at: "2026-09-04T21:00:00+08:00", last_run_at: "2026-09-03T21:00:00+08:00", last_status: "completed", last_error: null, profile: "architect", model: null, provider: null, skills: ["reflection"], deliver: "local", repeat: true, no_agent: false, has_prompt: true, has_script: false }];
  await page.route("**/api/assistant/capabilities", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, resident: true, resident_id: "resident-hermes", capabilities: { features: { run_submission: true, run_events_sse: true, run_stop: true, run_approval_response: true, run_clarification_response: true, run_messages: true, run_message_modes: ["steer", "queue"], session_resources: true } } }) }));
  await page.route("**/api/assistant/components", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ resident_id: "resident-hermes", owned: [{ name: "hermes-core", title: "Hermes Core", ref: "deployed-unit://core/hermes", owner_ref: "resident://hermes", state: "green", kind: "component" }, { name: "reflection", title: "Reflection Skill", owner_ref: "resident://hermes", state: "ready", kind: "skill" }], dependencies: [{ id: "brain-mcp", owner: "one-creator-system", health_state: "green", kind: "mcp" }, { id: "lark", owner: "info-interaction", health_state: "unavailable", kind: "plugin" }] }) }));
  await page.route("**/api/assistant/sessions", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, sessions: { object: "list", data: [{ id: "session-m7", title: "M7 验证会话", preview: "核对流式回复和来源", updated_at: "2026-09-04T12:00:00+08:00" }] } }) }));
  await page.route("**/api/assistant/sessions/session-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, session: { session: { id: "session-m7", messages: turnStarted ? [{ role: "user", content: "请给出当前判断" }, { role: "assistant", content: "先验证流式链路，再触发自动化。" }] : [{ role: "user", content: "已有问题" }, { role: "assistant", content: "已有回答保留在原生 Session。" }] } } }) }));
  await page.route("**/api/assistant/turns", async (route) => { turnStarted = true; return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "running", last_event_id: null }) }); });
  await page.route("**/api/assistant/runs/run-m7/events*", (route) => route.fulfill({ contentType: "text/event-stream", headers: { "cache-control": "no-store", "x-accel-buffering": "no" }, body: [
    { event: "message.delta", event_id: "run-m7:1", payload: { delta: "先验证流式链路，" } },
    { event: "tool.started", event_id: "run-m7:2", payload: { tool_call_id: "tool-1", name: "knowledge.read", arguments: { ref: "memory://global" } } },
    { event: "tool.done", event_id: "run-m7:3", payload: { tool_call_id: "tool-1", name: "knowledge.read", status: "completed", output: "evidence-bound" } },
    { event: "message.delta", event_id: "run-m7:4", payload: { delta: "再触发自动化。" } },
    { event: "run.completed", event_id: "run-m7:5", payload: { output: "先验证流式链路，再触发自动化。" } },
  ].map((event) => `data: ${JSON.stringify(event)}\n\n`).join("") }));
  await page.route("**/api/assistant/runs/run-m7", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, run_id: "run-m7", session_id: "session-m7", status: "completed", last_event_id: "run-m7:5" }) }));
  await page.route("**/api/assistant/runs/run-m7/*", (route) => route.request().url().includes("/events") ? route.fallback() : route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) }));
  await page.route("**/api/automation", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ observed_at: "2026-09-04T12:00:00+08:00", jobs, source: { ok: true, state: "ok", fetched_at: "2026-09-04T12:00:00+08:00" } }) }));
  await page.route("**/api/cron/job/daily-review", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...jobs[0], prompt: "复盘今日事实、判断和下一步。", script: null, project_ref: "project://one-creator", profile_ref: "team://role/architect", last_session_ref: "omnigent-session://daily-review" }) }));
  await page.route("**/api/cron/job/daily-review/runs?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ job_id: "daily-review", runs: [{ filename: "2026-09-03_210000.md", size: 640, modified: 1788430800, usage: { total_tokens: 1250, model: "codex" } }], total: 1, offset: 0 }) }));
  await page.route("**/api/cron/job/daily-review/run/2026-09-03_210000.md", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ job_id: "daily-review", filename: "2026-09-03_210000.md", content: "运行结论：M6 已完成，开始 M7。", snippet: "运行结论", usage: { total_tokens: 1250 } }) }));
  await page.route("**/api/cron/action", async (route) => { const body = route.request().postDataJSON() as { action: string; name?: string; schedule?: string }; if (body.action === "cron.create") jobs.push({ ...jobs[0]!, id: "new-job", name: body.name || "新自动化", schedule: body.schedule || "@daily", schedule_display: body.schedule || "@daily" }); return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, status: body.action === "cron.run" ? "running" : null, job: null, audit: { state: "recorded", receipt_id: `cron-${body.action}`, ref: { label: "cron receipt", href: "records://cron" } } }) }); });
}
