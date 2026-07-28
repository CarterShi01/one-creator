import { createServer } from "node:http";

const port = Number(process.env.OC_MOCK_BRAIN_PORT ?? 5312);

const status = (ok = true) => ({ ok, fetched_at: "2026-07-28T12:00:00Z", error: null });
const snapshot = {
  schema_version: 1,
  generated_at: "2026-07-28T12:00:00Z",
  generator: "partner-e2e",
  applied_intents: [],
  sources: Object.fromEntries(
    ["kanban", "boards", "runs", "records", "projects", "areas", "goals", "team", "memory", "notebook", "focus", "usage", "health", "infra"]
      .map((name) => [name, status()]),
  ),
  focus: { main_thread: "founder-secret-focus", week_top: ["other-secret"], not_doing: ["private-secret"] },
  decision_queue: [
    { id: "shared-message", kind: "blocked", severity: "high", summary: "shared message",
      evidence_ref: "kanban://shared-board/1", action_ref: "brain-mcp://kanban/shared-board/1", guide: "internal-guide" },
    { id: "other-message", kind: "blocked", severity: "high", summary: "other-secret message",
      evidence_ref: "kanban://other-board/2" },
  ],
  work_pipeline: { board: null, cursor: 0, ready: [], running: [], blocked: [], recent_events: [] },
  boards: {},
  runs: [
    { board: "shared-board", card_id: 1, run_id: 11, title: "shared run", assignee: "partner-role",
      status: "running", holder: "system", depends_on: [], unlocks: [], last_event: null },
    { board: "other-board", card_id: 2, run_id: 22, title: "other-secret run", assignee: "internal-role",
      status: "running", holder: "system", depends_on: [], unlocks: [], last_event: null },
  ],
  records: [
    { schema_version: 1, receipt_id: "shared-record", type: "run", timestamp: "2026-07-28T11:00:00Z",
      actor: "partner-role", target_refs: ["project://shared-public"], outcome: "completed",
      evidence_refs: ["kanban://shared-board/1"] },
    { schema_version: 1, receipt_id: "other-record", type: "run", timestamp: "2026-07-28T11:00:00Z",
      actor: "internal-role", target_refs: ["project://other-public"], outcome: "completed",
      evidence_refs: ["kanban://other-board/2"] },
  ],
  cost: {},
  health: { components: [] },
  infra: { buckets: { mechanism: [{ name: "secret-cron", presence: true, health: "ok", critical: false }] } },
  projects: [
    { slug: "shared-public", board: "shared-board", title: "Shared Project", category: "venture",
      substrate: "t0", remote: false, exposure: "public", description: "shared description",
      area: "founder-secret-area", goals: ["founder-secret-goal"], division: "internal-secret-division" },
    { slug: "listed-private", board: "private-board", title: "private-secret project", category: "venture",
      substrate: "t0", remote: false, exposure: "private" },
    { slug: "other-public", board: "other-board", title: "other-secret project", category: "venture",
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
  if (url.pathname === "/v1/chat/completions" && request.method === "POST") {
    let raw = "";
    for await (const chunk of request) raw += chunk;
    const leaked = ["other-secret", "private-secret", "secret-cron", "internal-secret-role"]
      .some((marker) => raw.includes(marker));
    response.writeHead(200, { "content-type": "application/json" });
    return response.end(JSON.stringify({ choices: [{ message: { content: leaked ? "LEAK" : "SCOPED" } }] }));
  }
  response.writeHead(404, { "content-type": "application/json" });
  response.end('{"error":"not_found"}');
});

server.listen(port, "127.0.0.1", () => console.log(`partner mock brain :${port}`));