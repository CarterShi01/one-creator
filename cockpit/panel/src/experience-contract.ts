import { createServer } from "node:http";
import { once } from "node:events";
import { assembleAuthorityReadSet } from "./experience/assemble.js";
import { postOcApp, TunnelRejected } from "./tunnel.js";

let failNotebook = false;
let failWorkitems = false;
let failProjects = false;
let failBoards = false;

const routes = new Map<string, unknown>([
  ["/v1/projects", { projects: [{ slug: "demo", title: "Demo", remote: false, exposure: "private", status: "active" }] }],
  ["/v1/areas", { areas: [] }],
  ["/v1/goals", { goals: [] }],
  ["/v1/focus", { main_thread: "Ship the human control loop", week_top: ["Accept work"], not_doing: [] }],
  ["/v1/workitems", { workitems: [{
    ref: "workitem://demo/wi_demo", id: "wi_demo", project_ref: "project://demo",
    title: "Close the loop", objective: "Prove acceptance", goal_refs: [], success_criteria: ["Accepted"],
    constraints: [], labels: {}, work_unit_ref: "work://demo/wi_demo-close-the-loop", status: "active",
    revision: 7, artifact_index_ref: null, ledger: [],
    execution: { state: "awaiting-acceptance", summary: { total: 1, done: 1, running: 0, blocked: 0, ready: 0, complete: true }, current_role_refs: ["agent://delivery"], current_hand_refs: [], exceptions: [] },
    execution_policy: {}, runtime: { board_ref: "kanban://demo/wi_demo-close-the-loop", root_card_ref: "kanban://demo/wi_demo-close-the-loop/root", binding_state: "bound" },
  }] }],
  ["/v1/team/roster", { roster: [] }],
  ["/v1/team/resources", { resources: [] }],
  ["/v1/team/drafts", { drafts: [] }],
  ["/v1/schedule/list", { ok: true, jobs: [{ id: "daily", name: "Daily", schedule: "0 9 * * *", enabled: true, state: "idle", prompt: "private body" }] }],
  ["/v1/desk/list?path=&limit=200", { ref: "desk://founder/", entries: [{ ref: "desk://founder/report.md", name: "report.md", kind: "file", size: 42, mtime_ns: 1, mime_type: "text/markdown" }], truncated: false }],
  ["/v1/notebook/list?limit=300", { entries: [{ ref: "notebook://ideas/demo.md", path: "ideas/demo.md", bytes: 10 }], count: 1, truncated: false }],
  ["/v1/memory/list", { entries: [{ ref: "memory://project/demo", scope: "project", slug: "demo", bytes: 20 }], count: 1 }],
  ["/v1/activity/query?view=panorama", { at: "2026-08-27T00:00:00Z", seats: [], projects: [], unknown_seats: 0 }],
  ["/v1/activity/query?view=candidates", { candidates: [] }],
  ["/v1/receipts?limit=200", { records: [{ schema_version: 1, receipt_id: "r1", type: "workitem", timestamp: "2026-08-27T00:00:00Z", actor: "founder", target_refs: ["workitem://demo/wi_demo"], outcome: "accepted", evidence_refs: ["work://demo/wi_demo-close-the-loop"] }] }],
  ["/v1/storage/health", { available: true, stale: false, generated_at: "2026-08-27T00:00:00Z", age_seconds: 0, ok: true, items: {}, summary: { total: 0, healthy: 0, unhealthy: 0, unavailable: 0 } }],
  ["/v1/operations/catalog", { available: true, health_available: false, buckets: { machine: [{ name: "host", ref: "machine://host", category: "machine", presence: true, health: "unknown", critical: true, expectations: [] }] }, findings: [] }],
  ["/v1/work-plan/boards?boards=demo%2Fwi_demo-close-the-loop&limit=500", {
    boards: [{ board: "demo/wi_demo-close-the-loop", cards: [{ id: "root", title: "Root", status: "done", assignee: "agent://delivery" }], truncated: false }],
  }],
]);

const server = createServer((request, response) => {
  const target = request.url ?? "/";
  if (target === "/v1/reject-conflict") {
    response.writeHead(409, { "content-type": "application/json" });
    response.end('{"error":"revision_conflict","detail":"expected revision 2, found 3"}');
    return;
  }
  if (failNotebook && target.startsWith("/v1/notebook/list")) {
    response.writeHead(503, { "content-type": "application/json" });
    response.end('{"error":"down"}');
    return;
  }
  if (failWorkitems && target.startsWith("/v1/workitems")) {
    response.writeHead(503, { "content-type": "application/json" });
    response.end('{"error":"down"}');
    return;
  }
  if (failProjects && target.startsWith("/v1/projects")) {
    response.writeHead(503, { "content-type": "application/json" });
    response.end('{"error":"down"}');
    return;
  }
  if (failBoards && target.startsWith("/v1/work-plan/board")) {
    response.writeHead(503, { "content-type": "application/json" });
    response.end('{"error":"board_down"}');
    return;
  }
  const value = routes.get(target);
  if (value === undefined) {
    response.writeHead(404, { "content-type": "application/json" });
    response.end('{"error":"not_found"}');
    return;
  }
  response.writeHead(200, { "content-type": "application/json" });
  response.end(JSON.stringify(value));
});

server.listen(0, "127.0.0.1");
await once(server, "listening");
const address = server.address();
if (address == null || typeof address === "string") throw new Error("test server has no address");
const options = { appUrl: `http://127.0.0.1:${address.port}`, bearer: "test", timeoutMs: 2_000 };

try {
  try {
    await postOcApp("/v1/reject-conflict", {}, options);
    throw new Error("expected upstream rejection");
  } catch (error) {
    if (!(error instanceof TunnelRejected) || error.status !== 409
        || error.message !== "expected revision 2, found 3") {
      throw new Error("upstream domain rejection was mislabeled as connectivity failure");
    }
  }
  const readSet = await assembleAuthorityReadSet(options, true);
  const item = readSet.workitems?.[0];
  if (item?.revision !== 7 || item.work_unit_ref !== "work://demo/wi_demo-close-the-loop") throw new Error("WorkItem CAS/context metadata missing");
  if (item.execution_state !== "awaiting-acceptance" || item.execution_summary.done !== 1) throw new Error("Board summary did not enrich WorkItem");
  if (readSet.board_graphs?.length !== 0 || readSet.project_intents == null) throw new Error("detail resources leaked into a list assembly");
  if (readSet.cron?.[0]?.has_prompt !== true || "prompt" in (readSet.cron?.[0] ?? {})) throw new Error("Cron metadata-only boundary failed");
  if (readSet.desk?.entries[0]?.name !== "report.md") throw new Error("Desk projection missing");
  if (readSet.learning.notebook?.length !== 1 || readSet.memory?.projects.length !== 1) throw new Error("Knowledge indexes missing");
  if (readSet.records?.[0]?.receipt_id !== "r1" || readSet.storage?.available !== true) throw new Error("Record/Storage projection missing");
  if (readSet.runs?.length !== 0 || readSet.infra.buckets.machine?.[0]?.health !== "unknown") throw new Error("Run/Infra projection semantics missing");
  if (readSet.sources.health?.state !== "unavailable") throw new Error("missing landed health was not explicit");
  if (readSet.sources.notebook?.state !== "ok") throw new Error("healthy source state missing");
  if (!readSet.sources.notebook?.fetched_at) throw new Error("per-source probe timestamp missing");

  failNotebook = true;
  const partial = await assembleAuthorityReadSet(options, true);
  if (partial.sources.notebook?.state !== "unavailable" || partial.sources.notebook.ok) throw new Error("source failure was not explicit");
  if (!partial.sources.notebook.error?.includes("upstream 503")) throw new Error("source failure lost its actionable upstream reason");
  if (partial.learning.notebook !== undefined) throw new Error("unavailable notebook was fabricated as known empty");

  failNotebook = false;
  failWorkitems = true;
  const noWorkitems = await assembleAuthorityReadSet(options, true);
  if (noWorkitems.sources.workitems?.state !== "unavailable") throw new Error("WorkItem failure was not explicit");
  if (noWorkitems.workitems !== undefined || noWorkitems.runs !== undefined) throw new Error("unavailable WorkItems were fabricated as empty");
  if (noWorkitems.boards !== null || noWorkitems.boards_detail !== undefined || noWorkitems.board_graphs !== undefined) {
    throw new Error("WorkItem-derived execution sources were fabricated as empty");
  }
  failWorkitems = false;
  failProjects = true;
  const noProjects = await assembleAuthorityReadSet(options, true);
  if (noProjects.sources.projects?.state !== "unavailable"
      || noProjects.sources.project_intents?.state !== "unavailable") {
    throw new Error("Project dependency failure was not propagated to Project Intent");
  }
  if (noProjects.project_intents !== null) {
    throw new Error("unavailable Project Intent dependency was fabricated as a known-empty graph map");
  }
  failProjects = false;
  failBoards = true;
  const noBoards = await assembleAuthorityReadSet(options, true);
  if (noBoards.sources.boards?.state !== "unavailable" || noBoards.boards !== null
      || noBoards.boards_detail !== undefined || noBoards.runs !== undefined) {
    throw new Error("fully unavailable Board dependency was fabricated as a known-empty execution projection");
  }
  if (noBoards.workitems?.[0]?.execution_state !== "awaiting-acceptance"
      || noBoards.workitems[0].execution_summary.done !== 1) {
    throw new Error("Panel board display failure overwrote OC App WorkItem semantics");
  }
  console.log("Panel experience contract: request-time resources, metadata boundary and failure semantics pass");
} finally {
  server.close();
}
