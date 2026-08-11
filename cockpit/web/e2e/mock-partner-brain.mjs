import { createServer } from "node:http";

const port = Number(process.env.OC_MOCK_BRAIN_PORT ?? 5312);
const botTools = [
  "area_upsert", "context_read", "goal_upsert", "memory_write", "profile_ask",
  "project_upsert", "record_append", "workitem_create", "team_upsert", "kanban_card",
];

const status = (ok = true) => ({ ok, fetched_at: "2026-07-28T12:00:00Z", error: null });
const snapshot = {
  schema_version: 1,
  generated_at: "2026-07-28T12:00:00Z",
  generator: "partner-e2e",
  applied_intents: [],
  sources: Object.fromEntries(
    ["kanban", "boards", "runs", "board_graphs", "workitems", "tasks", "records", "projects", "areas", "goals", "team", "memory", "notebook", "focus", "usage", "health", "infra"]
      .map((name) => [name, status()]),
  ),
  focus: { main_thread: "founder-secret-focus", week_top: ["other-secret"], not_doing: ["private-secret"] },
  decision_queue: [
    { id: "shared-message", kind: "blocked", severity: "high", summary: "shared message",
      evidence_ref: "kanban://shared-public/wi_shared-work/1", action_ref: "brain-mcp://kanban/shared-public/wi_shared-work/1", guide: "internal-guide" },
    { id: "other-message", kind: "blocked", severity: "high", summary: "other-secret message",
      evidence_ref: "kanban://other-public/wi_other-work/2" },
  ],
  work_pipeline: { board: null, cursor: 0, ready: [], running: [], blocked: [], recent_events: [] },
  boards: {},
  runs: [
    { board: "shared-public/wi_shared-work", card_id: 1, run_id: 11, title: "shared run", assignee: "partner-role",
      status: "running", holder: "system", depends_on: [], unlocks: [], last_event: null },
    { board: "other-public/wi_other-work", card_id: 2, run_id: 22, title: "other-secret run", assignee: "internal-role",
      status: "running", holder: "system", depends_on: [], unlocks: [], last_event: null },
  ],
  board_graphs: [
    { board: "shared-public/wi_shared-work", root_id: "1", cards: [
      { id: "1", title: "shared card", assignee: "partner-role", status: "running", run_id: 11, depth: 0 },
    ], links: [], truncated: false },
    { board: "other-public/wi_other-work", root_id: "2", cards: [
      { id: "2", title: "other-secret card", assignee: "internal-role", status: "running", run_id: 22, depth: 0 },
    ], links: [], truncated: false },
  ],
  workitems: [
    {
      id: "wi_shared", project_ref: "project://shared-public", title: "shared workitem",
      objective: "shared objective", goal_refs: ["goal://founder-secret-goal"],
      success_criteria: ["shared outcome"], constraints: ["founder-secret-constraint"],
      labels: { kind: "security", intent: "protect", source: "founder", impact: "high",
        urgency: "soon", risk: "high", horizon: "this-cycle", tags: ["founder-sensitive"] },
      business_status: "active", execution_state: "running",
      execution_summary: { total: 2, done: 0, running: 1, blocked: 0, ready: 1, complete: true },
      current_role_refs: ["agent://internal-role"], current_hand_refs: ["hand://codex-windows-dev"],
      exceptions: [{ kind: "graph-truncated", count: 1, summary: "founder-secret-guide" }],
      context_ref: "work://shared-public/wi_shared-work", context_revision: "founder-secret-revision",
      artifact_index_ref: "work://shared-public/wi_shared-work/artifact-index.yaml", coordinator_role_ref: "agent://hermes",
      required_role_refs: ["agent://internal-role"], allowed_role_refs: ["agent://internal-role"],
      preferred_hand_refs: ["hand://codex-windows-dev"], allowed_hand_refs: ["hand://codex-windows-dev"],
      workflow_ref: "workflow://founder-secret", root_card_ref: "kanban://shared-public/wi_shared-work/1",
      board_ref: "kanban://shared-public/wi_shared-work",
      execution_surface_ref: "cockpit://workitems/board", created_by_ref: "principal://founder",
      created_at: "2026-07-28T11:00:00Z", updated_at: "2026-07-28T11:30:00Z",
    },
    {
      id: "wi_other", project_ref: "project://other-public", title: "other-secret workitem",
      objective: "other-secret objective", goal_refs: [], success_criteria: ["other"], constraints: [],
      labels: { kind: "feature", intent: "build", source: "founder", impact: "low",
        urgency: "normal", risk: "low", horizon: "later", tags: [] },
      business_status: "active", execution_state: "pending",
      execution_summary: { total: null, done: null, running: null, blocked: null, ready: null, complete: false },
      current_role_refs: null, current_hand_refs: null, exceptions: [], context_ref: null,
      context_revision: null, artifact_index_ref: null, coordinator_role_ref: null,
      required_role_refs: [], allowed_role_refs: [], preferred_hand_refs: [], allowed_hand_refs: [],
      workflow_ref: null, root_card_ref: null, execution_surface_ref: null, created_by_ref: null,
      created_at: null, updated_at: null,
    },
  ],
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
  infra: { buckets: { mechanism: [{ name: "secret-cron", ref: "infra://secret-cron",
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

/** 「我的手」的可变台账(实施计划 W4)。 */
let mockHands = [];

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
  if (url.pathname === "/cockpit/snapshot") {
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify(snapshot));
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
