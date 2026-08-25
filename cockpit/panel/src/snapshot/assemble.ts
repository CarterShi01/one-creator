import type { SourceSnapshot, SourceStatus, WorkItemSourceRecord } from "../../../contract/snapshot.js";
import { fetchCockpitBackend, type TunnelOptions } from "../tunnel.js";
import { projectBoard } from "./boards.js";
import { projectTeam } from "./team.js";

type Row = Record<string, unknown>;

function object(value: unknown): Row {
  return value != null && typeof value === "object" && !Array.isArray(value) ? value as Row : {};
}

function rows(value: unknown, key: string): Row[] {
  const found = object(value)[key];
  return Array.isArray(found) ? found.filter((item): item is Row => item != null && typeof item === "object" && !Array.isArray(item)) : [];
}

function now(): string {
  return new Date().toISOString();
}

async function probe<T>(sources: Record<string, SourceStatus>, name: string, call: () => Promise<T>): Promise<T | null> {
  try {
    const value = await call();
    sources[name] = { ok: true, fetched_at: now(), error: null };
    return value;
  } catch (error) {
    sources[name] = {
      ok: false,
      fetched_at: now(),
      error: error instanceof Error ? error.name : "Error",
    };
    return null;
  }
}

function normalizeWorkItem(row: Row): WorkItemSourceRecord {
  const runtime = object(row.runtime);
  const policy = object(row.execution_policy);
  const context = object(row.context);
  const sources = Array.isArray(context.sources) ? context.sources.map(object) : [];
  const workUnit = sources.find((source) => source.id === "work-unit");
  return {
    id: String(row.id ?? ""),
    project_ref: String(row.project_ref ?? ""),
    title: String(row.title ?? ""),
    objective: String(row.objective ?? ""),
    goal_refs: Array.isArray(row.goal_refs) ? row.goal_refs.map(String) : [],
    success_criteria: Array.isArray(row.success_criteria) ? row.success_criteria.map(String) : [],
    constraints: Array.isArray(row.constraints) ? row.constraints.map(String) : [],
    labels: object(row.labels) as unknown as WorkItemSourceRecord["labels"],
    business_status: String(row.status ?? "active") as WorkItemSourceRecord["business_status"],
    execution_state: runtime.binding_state === "bound" ? "pending" : "unknown",
    execution_summary: { total: null, done: null, running: null, blocked: null, ready: null, complete: false },
    current_role_refs: null,
    current_hand_refs: null,
    exceptions: [],
    work_unit_ref: typeof workUnit?.ref === "string" ? workUnit.ref : null,
    artifact_index_ref: typeof row.artifact_index_ref === "string" ? row.artifact_index_ref : null,
    coordinator_role_ref: typeof policy.coordinator_role_ref === "string" ? policy.coordinator_role_ref : null,
    required_role_refs: Array.isArray(policy.required_role_refs) ? policy.required_role_refs.map(String) : [],
    allowed_role_refs: Array.isArray(policy.allowed_role_refs) ? policy.allowed_role_refs.map(String) : [],
    preferred_hand_refs: Array.isArray(policy.preferred_hand_refs) ? policy.preferred_hand_refs.map(String) : [],
    allowed_hand_refs: Array.isArray(policy.allowed_hand_refs) ? policy.allowed_hand_refs.map(String) : [],
    workflow_ref: typeof policy.workflow_ref === "string" ? policy.workflow_ref : null,
    root_card_ref: typeof runtime.root_card_ref === "string" ? runtime.root_card_ref : null,
    board_ref: typeof runtime.board_ref === "string" ? runtime.board_ref : null,
    execution_surface_ref: typeof runtime.board_ref === "string" ? runtime.board_ref : null,
    created_by_ref: typeof row.created_by_ref === "string" ? row.created_by_ref : null,
    created_at: typeof row.created_at === "string" ? row.created_at : null,
    updated_at: typeof row.updated_at === "string" ? row.updated_at : null,
  };
}

export async function assembleSourceSnapshot(options: TunnelOptions, founder: boolean): Promise<SourceSnapshot> {
  const sources: Record<string, SourceStatus> = {};
  const [projectDoc, areaDoc, goalDoc, focusDoc, workitemDoc, rosterDoc, resourceDoc, draftDoc] = await Promise.all([
    probe(sources, "projects", () => fetchCockpitBackend("/v1/projects", options)),
    probe(sources, "areas", () => fetchCockpitBackend("/v1/areas", options)),
    probe(sources, "goals", () => fetchCockpitBackend("/v1/goals", options)),
    probe(sources, "focus", () => fetchCockpitBackend("/v1/focus", options)),
    probe(sources, "workitems", () => fetchCockpitBackend("/v1/workitems", options)),
    probe(sources, "team", () => fetchCockpitBackend("/v1/team/roster", options)),
    probe(sources, "team_resources", () => fetchCockpitBackend("/v1/team/resources", options)),
    founder
      ? probe(sources, "team_drafts", () => fetchCockpitBackend("/v1/team/drafts", options))
      : Promise.resolve(null),
  ]);
  const rawWorkitems = rows(workitemDoc, "workitems");
  const workitems = rawWorkitems.map(normalizeWorkItem);
  const boards = [...new Set(rawWorkitems.flatMap((row) => {
    const ref = object(row.runtime).board_ref;
    return typeof ref === "string" && ref.startsWith("kanban://") ? [ref.slice("kanban://".length)] : [];
  }))];
  let failedBoards = 0;
  const projectedBoards = await Promise.all(boards.map(async (board) => {
    try {
      const query = `board=${encodeURIComponent(board)}`;
      const [cards, changes, pending] = await Promise.all([
        fetchCockpitBackend(`/v1/work-plan/board?${query}&limit=500`, options),
        fetchCockpitBackend(`/v1/execution/changes?${query}&limit=50`, options),
        fetchCockpitBackend(`/v1/execution/pending?${query}&limit=200`, options),
      ]);
      return projectBoard(board, cards, changes, pending);
    } catch {
      failedBoards += 1;
      return null;
    }
  }));
  const boardResults = projectedBoards.filter((value): value is NonNullable<typeof value> => value != null);
  sources.boards = {
    ok: failedBoards === 0,
    fetched_at: now(),
    error: failedBoards === 0 ? null : `${failedBoards}_board_sources_unavailable`,
  };
  const boardSummary = Object.assign({}, ...boardResults.map((result) => result.summary));
  const team = projectTeam(rosterDoc, resourceDoc, draftDoc);
  const focus = object(focusDoc);
  return {
    schema_version: 1,
    generated_at: now(),
    generator: "cockpit/panel-snapshot",
    applied_intents: [],
    sources,
    focus: {
      main_thread: typeof focus.main_thread === "string" ? focus.main_thread : "",
      week_top: Array.isArray(focus.week_top) ? focus.week_top.map(String) : [],
      not_doing: Array.isArray(focus.not_doing) ? focus.not_doing.map(String) : [],
    },
    decision_queue: boardResults.flatMap((result) => result.decisions),
    work_pipeline: { board: null, cursor: 0, ready: [], running: [], blocked: [], recent_events: [] },
    workitems,
    pending: boardResults.flatMap((result) => result.pending),
    boards: boardSummary,
    boards_detail: boardResults.flatMap((result) => result.details),
    cost: {},
    health: { components: [], summary: { total: 0, red: 0, critical_red: 0 } },
    infra: { buckets: {}, findings: [] },
    projects: rows(projectDoc, "projects") as unknown as SourceSnapshot["projects"],
    areas: rows(areaDoc, "areas") as unknown as SourceSnapshot["areas"],
    goals: rows(goalDoc, "goals") as unknown as SourceSnapshot["goals"],
    learning: { notebook: [], resources: [] },
    team,
    opportunity: [],
  };
}
