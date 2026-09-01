import { createServer } from "node:http";
import richAuthorityData from "./mock-authority-data.mjs";

const port = Number(process.env.OC_MOCK_BACKEND_PORT ?? 5312);
const botTools = [
  "area_upsert", "goal_upsert", "memory_write", "profile_ask",
  "project_upsert", "record_append", "team_upsert",
];

const status = (ok = true) => ({ ok, fetched_at: "2026-07-28T12:00:00Z", error: null });
const sparseAuthorityData = {
  schema_version: 1,
  observed_at: "2026-07-28T12:00:00Z",
  sources: Object.fromEntries(
    ["tasks", "records", "projects", "areas", "goals", "team", "memory", "notebook", "focus", "usage", "health", "infra"]
      .map((name) => [name, status()]),
  ),
  focus: { main_thread: "founder-secret-focus", week_top: ["other-secret"], not_doing: ["private-secret"] },
  decision_queue: [
    { id: "shared-message", kind: "blocked", severity: "high", summary: "shared message",
      evidence_ref: "kanban://shared-public/wi_shared-work/1", action_ref: "kanban://shared-public/wi_shared-work/1", guide: "internal-guide" },
    { id: "other-message", kind: "blocked", severity: "high", summary: "other-secret message",
      evidence_ref: "kanban://other-public/wi_other-work/2" },
  ],
  work_pipeline: { board: null, cursor: 0, ready: [], running: [], blocked: [], recent_events: [] },
  boards: {},
  records: [
    { schema_version: 1, receipt_id: "shared-record", type: "run", timestamp: "2026-07-28T11:00:00Z",
      actor: "partner-role", target_refs: ["project://shared-public"], outcome: "completed",
      evidence_refs: ["kanban://shared-public/wi_shared-work/1"] },
    { schema_version: 1, receipt_id: "other-record", type: "run", timestamp: "2026-07-28T11:00:00Z",
      actor: "internal-role", target_refs: ["project://other-public"], outcome: "completed",
      evidence_refs: ["kanban://other-public/wi_other-work/2"] },
  ],
  cost: {},
  health: { components: [] },
  infra: { buckets: { mechanism: [{ name: "secret-cron", ref: "deployed-unit://core/secret-cron",
    category: "mechanism", presence: true, health: "ok", critical: false }] } },
  projects: [
    { slug: "shared-public", board: "shared-public/wi_shared-work", title: "Shared Project", category: "venture",
      substrate: "t0", remote: false, exposure: "public", description: "shared description",
      area: "founder-secret-area", goals: ["founder-secret-goal"], division: "internal-secret-division" },
    { slug: "listed-private", board: "listed-private/wi_private-work", title: "private-secret project", category: "venture",
      substrate: "t0", remote: false, exposure: "private" },
    { slug: "other-public", board: "other-public/wi_other-work", title: "other-secret project", category: "venture",
      substrate: "t0", remote: false, exposure: "public", description: "other-secret description" },
  ],
  areas: [{
    slug: "venture", title: "founder-secret-area", why: "founder-secret-area-why",
    standard: "founder-secret-standard", budget: 100, status: "active", objects: ["SecretObject"],
  }],
  goals: [{
    slug: "secret-goal", title: "founder-secret-goal", why: "founder-secret-goal-why",
    area: "venture", success: ["founder-secret-success"], status: "active",
  }],
  learning: { memory: [{ slug: "shared-public", bytes: 100, remote: false }], notebook: [] },
  team: {
    roster: [{ name: "internal-secret-role" }],
    portal: {
      stats: { roles: 1, resources: 0, by_kind: {}, marketplaces: 0 },
      roles: [{
        name: "internal-secret-role", division: "internal-secret-division", hand: "hermes",
        is_orchestrator: false, does: "internal-secret-role-does", resources: {},
      }],
      resources: [],
      health: { orphans: [], thin_roles: [], no_desc: [], dup_desc: [] },
    },
  },
  opportunity: [],
};

// The default browser suite gets a dense authority dataset so it can exercise
// every page. Partner/member suites keep the deliberately sparse, sensitive
// dataset used by their ACL assertions. Neither dataset is served as a global
// browser payload; both are translated into the same granular OC App routes.
const authorityData = process.env.OC_MOCK_DATASET === "rich"
  ? richAuthorityData
  : sparseAuthorityData;

/** 「我的手」的可变台账(实施计划 W4)。 */
let mockHands = [
  { label: "mac-air", engine: "claude-code", issued_at: "2026-08-12T09:10:00+08:00", last_seen: "2026-08-31T21:38:00+08:00", revoked: false },
  { label: "windows-vps", engine: "codex", issued_at: "2026-08-20T14:20:00+08:00", last_seen: "2026-08-31T21:34:00+08:00", revoked: false },
];
const mockMemberCredentials = {
  alice: [
    { label: "alice-mac", engine: "codex", kind: "hand", issued_at: "2026-08-12T09:10:00+08:00", last_seen: "2026-08-31T21:38:00+08:00", expires_at: null, revoked: false },
  ],
  bob: [
    { label: "bob-laptop", engine: "cc", kind: "hand", issued_at: "2026-08-20T14:20:00+08:00", last_seen: "2026-08-31T21:34:00+08:00", expires_at: null, revoked: false },
  ],
};
const mockTriage = {
  alice: { revision: 0, marks: {} },
  bob: { revision: 0, marks: {} },
};

async function jsonBody(request) {
  let raw = "";
  for await (const chunk of request) raw += chunk;
  return raw ? JSON.parse(raw) : {};
}

function bearerUser(request) {
  const token = String(request.headers.authorization ?? "").replace(/^Bearer\s+/i, "");
  const match = /^oc1\.(alice|bob)$/.exec(token);
  return match?.[1] ?? null;
}

function account(user) {
  const role = user === "alice" ? "owner" : "member";
  const permissions = [
    "assistant.use", "schedule.manage", "automation.manage", "runtime.workbench",
    "runtime.infrastructure", "team.govern", "team.optimize", "architecture.use",
    ...(role === "owner" ? ["account.manage"] : []),
  ];
  return {
    id: user, display_name: user === "alice" ? "Alice" : "Bob", role,
    status: "active", session_epoch: 1, permission_profile: "full-collaborator",
    permission_overrides: {}, permission_revision: 1,
    effective_permissions: permissions, last_login_at: "2026-09-01T00:00:00Z",
  };
}

const refs = (values) => Array.isArray(values)
  ? values.map((value) => typeof value === "string" ? value : value?.href).filter(Boolean)
  : [];

function projects() {
  return (authorityData.projects ?? []).flatMap((entry) =>
    Array.isArray(entry.projects) ? entry.projects : [entry]);
}

function infraBuckets() {
  if (!Array.isArray(authorityData.infra)) return authorityData.infra?.buckets ?? {};
  const keys = { "机器": "machine", "手": "hand", "机制": "mechanism", "硬件": "hardware", "账号": "account" };
  return Object.fromEntries(authorityData.infra.map((group) => [
    keys[group.category] ?? group.category,
    (group.items ?? []).map((item) => ({ ...item, category: keys[group.category] ?? group.category })),
  ]));
}

function sourceRecords() {
  return (authorityData.records ?? []).map((record) => ({
    ...record,
    timestamp: record.timestamp ?? record.at,
    target_refs: record.target_refs ?? refs(record.targets),
    evidence_refs: record.evidence_refs ?? refs(record.evidence),
  }));
}

function nativeAuthorityResponse(url) {
  const portal = authorityData.team?.portal ?? {};
  const roster = portal.roster ?? portal.roles ?? [];
  const learning = authorityData.learning ?? {};
  const focus = authorityData.focus ?? {};
  const routes = {
    "/v1/projects": { projects: projects() },
    "/v1/areas": { areas: authorityData.areas ?? [] },
    "/v1/goals": { goals: authorityData.goals ?? [] },
    "/v1/focus": {
      main_thread: focus.main_thread ?? focus.mainline ?? "",
      week_top: focus.week_top ?? focus.weekly ?? [],
      not_doing: focus.not_doing ?? focus.notdoing ?? [],
    },
    "/v1/team/roster": {
      roles: roster.map((role) => ({
        name: role.name,
        division: role.division,
        hand: role.hand,
        is_orchestrator: role.is_orchestrator,
        description: role.does,
        skills: [], connectors: [], plugins: [],
      })),
    },
    "/v1/team/resources": { resources: portal.resources ?? [] },
    "/v1/team/drafts": { drafts: [] },
    "/v1/team/ops/overview": portal.ops ?? {
      providers: [], runs: [], routines: [], tasksets: [],
      stats: { candidates: 0, active_routines: 0, reviewed_tasksets: 0 },
    },
    "/v1/schedule/list": { jobs: (authorityData.cron ?? []).map((job) => ({
      ...job,
      prompt: job.has_prompt ? "present" : undefined,
      script: job.has_script ? "present" : undefined,
    })) },
    "/v1/desk/list": {
      ref: authorityData.desk?.root_ref ?? "desk://",
      entries: authorityData.desk?.entries ?? [],
      truncated: authorityData.desk?.truncated === true,
    },
    "/v1/notebook/list": { entries: authorityData.notebook ?? learning.notebook ?? [] },
    "/v1/memory/list": { entries: authorityData.memory
      ? [...(authorityData.memory.global ?? []), ...(authorityData.memory.projects ?? [])]
      : learning.memory ?? [], current: authorityData.memory?.current ?? null },
    "/v1/receipts": { records: sourceRecords() },
    "/v1/storage/health": authorityData.storage ?? { available: false, stale: false },
    "/v1/operations/catalog": {
      available: true,
      health_available: true,
      buckets: infraBuckets(),
      findings: authorityData.infraFindings ?? authorityData.infra?.findings ?? [],
    },
  };
  if (url.pathname in routes) return routes[url.pathname];
  if (url.pathname === "/v1/assistant/capabilities") {
    return {
      ok: true,
      resident: true,
      resident_id: "resident-hermes",
      sessions: true,
      streaming: true,
      approvals: true,
      clarification: true,
    };
  }
  if (url.pathname === "/v1/operations/resident-status") {
    return {
      resident_id: "resident-hermes",
      owned: [
        { name: "hermes-core", title: "Hermes Core", ref: "deployed-unit://core/hermes-core", owner_ref: "resident://hermes", state: "green" },
        { name: "resident-event-store", title: "Session Event Store", ref: "deployed-unit://core/resident-event-store", owner_ref: "resident://hermes", state: "green" },
        { name: "resident-scheduler", title: "Resident Scheduler", ref: "deployed-unit://core/resident-scheduler", owner_ref: "resident://hermes", state: "green" },
      ],
      dependencies: [
        { id: "oc-app", owner: "one-creator-system", health_state: "green" },
        { id: "brain-mcp", owner: "one-creator-system", health_state: "green" },
        { id: "lark", owner: "info-interaction", health_state: "green" },
        { id: "omnigent", owner: "resident-automation", health_state: "green" },
      ],
    };
  }
  if (url.pathname === "/v1/assistant/sessions") {
    return { sessions: [
      { id: "oc_algorithm_weekly", title: "算法训练周复盘", preview: "本周 5/8，道题失败模式集中在窗口不变量", updated_at: "2026-08-31T21:30:00+08:00" },
      { id: "oc_cockpit_review", title: "Cockpit 体验复盘", preview: "逐页审查信息层级与操作路径", updated_at: "2026-08-31T20:10:00+08:00" },
      { id: "oc_infra_triage", title: "基础设施异常分诊", preview: "3 个红色健康信号等待确认", updated_at: "2026-08-31T18:45:00+08:00" },
    ] };
  }
  const assistantSession = /^\/v1\/assistant\/sessions\/([^/]+)$/.exec(url.pathname);
  if (assistantSession) {
    const id = assistantSession[1];
    return { session: { id, title: id === "oc_algorithm_weekly" ? "算法训练周复盘" : "Resident Hermes 会话", messages: [
      { role: "user", content: "帮我总结 algorithm_practice 本周训练进展，并指出下一步最值得验证的判断。" },
      { role: "assistant", content: "本周已完成 5/8 道数组与字符串练习，模式笔记形成第一版。下一步不要直接增加题量：先验证“DP 的瓶颈是状态定义”这一前提，分别记录状态选择、转移推导、实现和调试耗时，再决定训练配比。" },
    ] } };
  }
  if (url.pathname === "/v1/notebook/read") {
    const ref = url.searchParams.get("ref") ?? "";
    const title = ref.split("/").at(-1)?.replace(/\.md$/, "") ?? "笔记";
    return { file: ref, content: `# ${title}\n\n这是一条来自隔离验证集的真实结构化笔记。\n\n- 观察：先描述发生了什么\n- 判断：说明为什么重要\n- 下一步：给出可验证的动作\n\n关联项目：algorithm_practice` };
  }
  if (url.pathname === "/v1/project-intent/graph") {
    const project = url.searchParams.get("project") ?? "";
    return authorityData.project_intents?.[project] ?? {
      project_ref: `project://${project}`,
      fingerprint: "empty",
      nodes: [],
      edges: [],
      root_intents: [],
      errors: [],
    };
  }
  if (url.pathname === "/v1/project-intent/read") {
    const ref = url.searchParams.get("node_ref") ?? "";
    const body = authorityData.project_intent_bodies?.[ref];
    return body == null ? null : { ref, body };
  }
  if (url.pathname === "/v1/memory/read") {
    const ref = url.searchParams.get("uri") ?? "";
    const body = authorityData.memory_bodies?.[ref];
    return body == null ? null : { ref, body };
  }
  if (url.pathname === "/v1/work/tasks") {
    const project = url.searchParams.get("project") ?? "";
    return { board: `${project}/_work`, tasks: authorityData.project_tasks?.[project] ?? [] };
  }
  if (url.pathname === "/v1/work/graph") {
    const project = url.searchParams.get("project") ?? "";
    const cards = authorityData.project_tasks?.[project] ?? [];
    return {
      root_id: cards.find((card) => card.root_task_id === card.id)?.id ?? "",
      cards,
      links: cards.flatMap((card) => card.dependencies.map((parent) => ({ parent, child: card.id }))),
      truncated: false,
    };
  }
  if (url.pathname === "/v1/runtime-center") {
    return authorityData.runtime_center ?? null;
  }
  return null;
}

const server = createServer(async (request, response) => {
  const url = new URL(request.url ?? "/", `http://${request.headers.host}`);
  if (url.pathname === "/health") {
    response.writeHead(200, { "content-type": "application/json" });
    return response.end('{"ok":true}');
  }
  if (url.pathname === "/admission") {
    response.writeHead(200, { "content-type": "application/json" });
    return response.end('{"keys":[]}');
  }
  if (url.pathname === "/omnigent") {
    response.writeHead(200, { "content-type": "text/html; charset=utf-8" });
    return response.end(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      :root{color-scheme:dark;font:14px ui-monospace,SFMono-Regular,Consolas,monospace;background:#11161c;color:#dbe4ec}
      *{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;grid-template-rows:44px 1fr;background:#11161c}
      header{display:flex;align-items:center;gap:16px;padding:0 18px;border-bottom:1px solid #2a343e;background:#151b22}
      .live{color:#79d2aa}.layout{display:grid;grid-template-columns:220px 1fr;min-height:0}
      aside{padding:14px;border-right:1px solid #2a343e;color:#91a0ad}.session{margin-top:12px;padding:10px;border:1px solid #33414c;background:#192129;color:#dbe4ec}
      main{padding:18px}.crumb{color:#8da1b2}.terminal{margin-top:14px;border:1px solid #33414c;background:#0c1116;min-height:430px;padding:18px;line-height:1.8}
      .prompt{color:#65c7a0}.muted{color:#70808e}
    </style></head><body><header><strong>OMNIGENT EXECUTION</strong><span class="live">● connected</span><span>algorithm_practice / Task #103</span></header>
    <div class="layout"><aside>SESSIONS<div class="session">数组与字符串模式训练<br><small class="live">RUNNING · codex</small></div></aside>
    <main><div class="crumb">/workspace/algorithm_practice · src/sliding_window.cpp</div><div class="terminal">
      <div><span class="prompt">$</span> cmake --build build && ctest --test-dir build</div>
      <div>[100%] Built target algorithm_tests</div><div>Test project /workspace/algorithm_practice/build</div>
      <div>1/8 sliding_window_minimum ........ Passed</div><div>2/8 longest_unique_substring ...... Passed</div>
      <div class="muted">Codex: 正在补充空字符串与单元素边界用例…</div><br><div><span class="prompt">›</span> _</div>
    </div></main></div></body></html>`);
  }
  if (url.pathname === "/v1/account/authenticate" && request.method === "POST") {
    const body = await jsonBody(request);
    const valid = (body.user_id === "alice" && body.password === "partner-test-password")
      || (body.user_id === "bob" && body.password === "member-test-password");
    response.writeHead(valid ? 200 : 401, { "content-type": "application/json" });
    return response.end(JSON.stringify(valid
      ? { ok: true, account: account(body.user_id), session_token: `oc1.${body.user_id}` }
      : { ok: false, error: "bad_credentials" }));
  }
  if (url.pathname === "/v1/account/activate" && request.method === "POST") {
    const body = await jsonBody(request);
    const valid = body.code === "good-invite-code";
    response.writeHead(valid ? 200 : 400, { "content-type": "application/json" });
    return response.end(JSON.stringify(valid
      ? { ok: true, account: account("bob"), session_token: "oc1.bob" }
      : { ok: false, error: "invalid_invite" }));
  }
  if (url.pathname === "/v1/account/self" && request.method === "GET") {
    const user = bearerUser(request);
    response.writeHead(user ? 200 : 401, { "content-type": "application/json" });
    return response.end(JSON.stringify(user
      ? { ok: true, account: account(user), projects: ["shared-public", "listed-private", "other-public"] }
      : { ok: false, error: "unauthorized" }));
  }
  if (url.pathname === "/v1/account/permission-catalog" && request.method === "GET") {
    response.writeHead(200, { "content-type": "application/json" });
    const ids = [
      ["assistant.use", "助理", "提问并控制助理运行", "standard"],
      ["schedule.manage", "定时任务", "查看和管理团队定时任务", "standard"],
      ["automation.manage", "自动执行", "管理 Runner 和自动执行策略", "elevated"],
      ["runtime.workbench", "执行台", "进入并控制团队执行现场", "elevated"],
      ["runtime.infrastructure", "执行基础设施", "管理 Host、工作区和 Runner 放置", "elevated"],
      ["team.govern", "团队治理", "创建和裁决团队治理草案", "standard"],
      ["team.optimize", "团队优化", "运行 Team Ops 与 Skill 演化", "elevated"],
      ["architecture.use", "架构能力", "使用 OC 架构能力和专用凭据", "elevated"],
    ];
    return response.end(JSON.stringify({ ok: true, catalog: {
      version: 1,
      profiles: [{ id: "full-collaborator", label: "完整协作者", description: "除账号管理外可使用全部能力" }],
      permissions: ids.map(([id, label, description, risk]) => ({ id, label, description, risk, default_profiles: ["full-collaborator"] })),
      fixed_permissions: [{ id: "account.manage", label: "账号与权限管理", description: "管理成员账号", delegable: false }],
    } }));
  }
  if (url.pathname === "/v1/account/accounts" && request.method === "GET") {
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, users: [account("alice"), account("bob")] }));
  }
  if (url.pathname === "/v1/account/accounts/permissions" && request.method === "POST") {
    const body = await jsonBody(request);
    const row = account(String(body.user_id || "bob"));
    row.permission_overrides = body.permission_overrides ?? {};
    row.permission_revision = Number(body.expected_revision ?? 1) + 1;
    row.effective_permissions = row.effective_permissions.filter((id) => row.permission_overrides[id] !== false);
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, changed: true, user: row }));
  }
  if (["/v1/account/accounts/status", "/v1/account/accounts/revoke-sessions"].includes(url.pathname) && request.method === "POST") {
    const body = await jsonBody(request);
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, user: account(String(body.user_id || "bob")) }));
  }
  if (url.pathname === "/v1/account/accounts/invite" && request.method === "POST") {
    const body = await jsonBody(request);
    response.writeHead(201, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, code: "invite-once-demo", user: {
      ...account(String(body.user_id || "partner-new")), role: "member", status: "invited",
    } }));
  }
  if (url.pathname === "/v1/account/accounts/credentials" && request.method === "GET") {
    const user = url.searchParams.get("user_id") ?? "";
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, credentials: mockMemberCredentials[user] ?? [] }));
  }
  if (url.pathname === "/v1/account/accounts/credentials/revoke" && request.method === "POST") {
    const body = await jsonBody(request);
    const rows = mockMemberCredentials[String(body.user_id)] ?? [];
    const hit = rows.find((row) => row.label === body.label && row.kind === body.kind && !row.revoked);
    if (hit) hit.revoked = true;
    response.writeHead(hit ? 200 : 404, { "content-type": "application/json" });
    return response.end(JSON.stringify(hit ? { ok: true } : { error: "not_found" }));
  }
  if (url.pathname === "/v1/account/hands" && request.method === "GET") {
    const user = bearerUser(request);
    response.writeHead(user ? 200 : 401, { "content-type": "application/json" });
    return response.end(JSON.stringify(user ? { ok: true, hands: mockHands } : { ok: false, error: "unauthorized" }));
  }
  if (url.pathname === "/v1/account/preferences/cockpit-triage" && request.method === "GET") {
    const user = bearerUser(request);
    response.writeHead(user ? 200 : 401, { "content-type": "application/json" });
    return response.end(JSON.stringify(user
      ? { ok: true, ...mockTriage[user] }
      : { ok: false, error: "unauthorized" }));
  }
  if (url.pathname === "/v1/account/preferences/cockpit-triage" && request.method === "POST") {
    const user = bearerUser(request);
    if (!user) {
      response.writeHead(401, { "content-type": "application/json" });
      return response.end('{"ok":false,"error":"unauthorized"}');
    }
    const body = await jsonBody(request);
    const state = mockTriage[user];
    if (body.operation === "mark") {
      state.marks[body.message_id] = body.state === "snoozed"
        ? { state: "snoozed", until: Date.now() + 2 * 60 * 60 * 1000 }
        : { state: "done" };
    } else if (body.operation === "restore") {
      delete state.marks[body.message_id];
    } else if (body.operation === "restore_all") {
      state.marks = {};
    } else if (body.operation === "prune") {
      const live = new Set(body.message_ids ?? []);
      state.marks = Object.fromEntries(Object.entries(state.marks).filter(([id]) => live.has(id)));
    }
    state.revision += 1;
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, ...state }));
  }
  if (url.pathname === "/v1/account/hands" && request.method === "POST") {
    if (!bearerUser(request)) {
      response.writeHead(401, { "content-type": "application/json" });
      return response.end('{"ok":false,"error":"unauthorized"}');
    }
    const body = await jsonBody(request);
    mockHands.push({ label: body.label, engine: body.engine, issued_at: "2026-08-04T00:00:00Z", last_seen: null, revoked: false });
    response.writeHead(201, { "content-type": "application/json" });
    return response.end(JSON.stringify({ ok: true, label: body.label, engine: body.engine, token: "one-time-token-abc123" }));
  }
  if (url.pathname.startsWith("/v1/account/hands/") && request.method === "DELETE") {
    const label = decodeURIComponent(url.pathname.slice("/v1/account/hands/".length));
    const before = mockHands.length;
    mockHands = mockHands.filter((hand) => hand.label !== label);
    const found = before !== mockHands.length && bearerUser(request);
    response.writeHead(found ? 200 : 404, { "content-type": "application/json" });
    return response.end(JSON.stringify(found ? { ok: true, revoked: true } : { ok: false, error: "not_found" }));
  }
  if (url.pathname.startsWith("/v1/") && request.method === "GET") {
    const value = nativeAuthorityResponse(url);
    if (value != null && bearerUser(request)) {
      response.writeHead(200, { "content-type": "application/json" });
      return response.end(JSON.stringify(value));
    }
  }
  if (url.pathname === "/mcp" && request.method === "POST") {
    let raw = "";
    for await (const chunk of request) raw += chunk;
    const rpc = JSON.parse(raw);
    // ── MCP session 握手 ─────────────────────────────────────────────────────
    //
    // `panel/src/tunnel.ts::openMcpSession()` 要求 initialize 的**响应头**里带
    // `mcp-session-id`,拿不到就抛 `TunnelUnreachable("initialize missing session id")`
    // → 所有 `callTool` 一律 503。这个 fixture 此前只实现了 tools/*,**从来没实现过握手**,
    // 也就是说 partner 套件里每一条走 callTool 的断言都不可能绿。
    //
    // 之所以五个月没人发现:它们全排在 `展开 OC 助手` 那次点击**后面**,用例在到达
    // 之前就已经死了。**一条用例里,第一个坏断言之后的所有断言都等于不存在** ——
    // 这正是「长期红的套件等于没有套件」的具体形态。
    if (rpc.method === "initialize") {
      response.writeHead(200, { "content-type": "application/json", "mcp-session-id": "partner-fixture-session" });
      return response.end(JSON.stringify({
        jsonrpc: "2.0", id: rpc.id,
        result: {
          protocolVersion: "2025-06-18",
          capabilities: { tools: {} },
          serverInfo: { name: "partner-mock-brain", version: "0" },
        },
      }));
    }
    // notifications/* 是单向通知,没有 id,回 202 空体即可(有 id 的话回 null result)。
    if (typeof rpc.method === "string" && rpc.method.startsWith("notifications/")) {
      response.writeHead(202, { "content-type": "application/json" });
      return response.end("");
    }
    response.writeHead(200, { "content-type": "application/json" });
    if (rpc.method === "tools/list") {
      return response.end(JSON.stringify({
        jsonrpc: "2.0", id: rpc.id,
        result: { tools: botTools.map((name) => ({ name, inputSchema: { type: "object" } })) },
      }));
    }
    if (rpc.method === "tools/call" && rpc.params?.name === "kanban_card") {
      const args = rpc.params.arguments ?? {};
      const value = args.board === "shared-board" && String(args.task_id) === "1"
        ? {
            id: "1", title: "shared card", status: "running", assignee: "partner-role",
            run_id: 11, body: "shared card body", result: null,
            parents: [], comments: [{ author: "partner-role", body: "shared comment" }],
            attachments: [], context: "MUST_NOT_CROSS_CORE_WHITELIST",
          }
        : { error: "not_found" };
      return response.end(JSON.stringify({
        jsonrpc: "2.0", id: rpc.id,
        result: { content: [{ type: "text", text: JSON.stringify(value) }] },
      }));
    }
    // ── 用户维度(实施计划 W0/W4/W5)———————————————————————————————
    //
    // 只 mock 到「让前端那条路跑通」为止。这些工具在真私域里各有闸门与存储,
    // 而 e2e 要验的是**浏览器这一跳**:登录 → 授权项目 → 归属徽标 → 我的手。
    const USER_TOOLS = {
      user_authenticate: (a) =>
        a.user_id === "bob" && a.password === "member-test-password"
          ? { ok: true, user: { id: "bob", role: "member", session_epoch: 1 } }
          : { ok: false, error: "bad_credentials" },
      // 授权项目来自项目声明层的 members(读时算),不再来自 env。
      user_projects: () => ({ ok: true, projects: ["shared-public"] }),
      user_session_check: () => ({ ok: true, epoch: 1 }),
      user_activate: (a) =>
        a.code === "good-invite-code"
          ? { ok: true, user: { id: "bob", role: "member", session_epoch: 1 } }
          : { ok: false, error: "invalid_invite" },
      hand_list: () => ({ ok: true, hands: mockHands }),
      hand_issue: (a) => {
        mockHands.push({ label: a.label, engine: a.engine, issued_at: "2026-08-04T00:00:00",
                         last_seen: null, revoked: false });
        // 明文只在这一次返回值里出现 —— 与私域 `admission.generate()` 同纪律。
        return { ok: true, label: a.label, engine: a.engine, token: "one-time-token-abc123" };
      },
      hand_revoke: (a) => {
        const before = mockHands.length;
        mockHands = mockHands.filter((h) => h.label !== a.label);
        return mockHands.length < before ? { ok: true, revoked: true } : { ok: false, error: "not_found" };
      },
    };
    const handler = USER_TOOLS[rpc.params?.name];
    if (rpc.method === "tools/call" && handler) {
      return response.end(JSON.stringify({
        jsonrpc: "2.0", id: rpc.id,
        result: { content: [{ type: "text", text: JSON.stringify(handler(rpc.params.arguments ?? {})) }] },
      }));
    }
    return response.end(JSON.stringify({
      jsonrpc: "2.0", id: rpc.id, error: { code: -32601, message: "tool unavailable in partner fixture" },
    }));
  }
  if (url.pathname === "/v1/chat/completions" && request.method === "POST") {
    let raw = "";
    for await (const chunk of request) raw += chunk;
    const leaked = ["other-secret", "private-secret", "secret-cron", "internal-secret-role",
      "founder-secret-constraint", "founder-secret-guide", "ctx-founder-secret"]
      .some((marker) => raw.includes(marker));
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ choices: [{ message: { content: leaked ? "LEAK" : "SCOPED" } }] }));
  }
  response.writeHead(404, { "content-type": "application/json" });
  response.end('{"error":"not_found"}');
});

server.listen(port, "127.0.0.1", () => console.log(`partner mock brain :${port}`));
