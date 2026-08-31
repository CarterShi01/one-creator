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
let mockHands = [];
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
  return { id: user, role: "member", session_epoch: 1 };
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
      : learning.memory ?? [] },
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
  if (url.pathname === "/v1/project-intent/graph") {
    return { project: url.searchParams.get("project"), nodes: [], links: [], truncated: false };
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
