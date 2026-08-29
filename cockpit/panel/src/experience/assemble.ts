import type { SourceRecord, AuthorityReadSet, SourceStatus, WorkItemSourceRecord } from "../../../contract/authority-read.js";
import type { CardGraph } from "../../../contract/board.js";
import { fetchOcApp, type TunnelOptions } from "../tunnel.js";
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

function probeError(error: unknown): string {
  if (!(error instanceof Error)) return String(error).slice(0, 240);
  const status = (error as Error & { status?: unknown }).status;
  const prefix = typeof status === "number" ? `upstream ${status}: ` : "";
  const message = error.message.trim() || error.name;
  return `${prefix}${message}`.slice(0, 240);
}

async function probe<T>(sources: Record<string, SourceStatus>, name: string, call: () => Promise<T>): Promise<T | null> {
  try {
    const value = await call();
    if (value == null) {
      sources[name] = { ok: false, state: "unavailable", fetched_at: now(), error: "not_found" };
      return null;
    }
    sources[name] = { ok: true, state: "ok", fetched_at: now(), error: null };
    return value;
  } catch (error) {
    sources[name] = {
      ok: false,
      state: "unavailable",
      fetched_at: now(),
      error: probeError(error),
    };
    return null;
  }
}

export function normalizeWorkItem(row: Row): WorkItemSourceRecord {
  const runtime = object(row.runtime);
  const execution = object(row.execution);
  const executionSummary = object(execution.summary);
  const policy = object(row.execution_policy);
  const context = object(row.context);
  const sources = Array.isArray(context.sources) ? context.sources.map(object) : [];
  const workUnit = sources.find((source) => source.id === "work-unit");
  return {
    ref: typeof row.ref === "string" ? row.ref : null,
    revision: typeof row.revision === "number" ? row.revision : null,
    id: String(row.id ?? ""),
    project_ref: String(row.project_ref ?? ""),
    title: String(row.title ?? ""),
    objective: String(row.objective ?? ""),
    goal_refs: Array.isArray(row.goal_refs) ? row.goal_refs.map(String) : [],
    success_criteria: Array.isArray(row.success_criteria) ? row.success_criteria.map(String) : [],
    constraints: Array.isArray(row.constraints) ? row.constraints.map(String) : [],
    labels: object(row.labels) as unknown as WorkItemSourceRecord["labels"],
    business_status: String(row.status ?? "active") as WorkItemSourceRecord["business_status"],
    execution_state: String(execution.state ?? (runtime.binding_state === "bound" ? "pending" : "unknown")) as WorkItemSourceRecord["execution_state"],
    execution_summary: {
      total: typeof executionSummary.total === "number" ? executionSummary.total : null,
      done: typeof executionSummary.done === "number" ? executionSummary.done : null,
      running: typeof executionSummary.running === "number" ? executionSummary.running : null,
      blocked: typeof executionSummary.blocked === "number" ? executionSummary.blocked : null,
      ready: typeof executionSummary.ready === "number" ? executionSummary.ready : null,
      complete: executionSummary.complete === true,
    },
    current_role_refs: Array.isArray(execution.current_role_refs) ? execution.current_role_refs.map(String) : null,
    current_hand_refs: Array.isArray(execution.current_hand_refs) ? execution.current_hand_refs.map(String) : null,
    exceptions: Array.isArray(execution.exceptions) ? execution.exceptions.map(object) as WorkItemSourceRecord["exceptions"] : [],
    work_unit_ref: typeof row.work_unit_ref === "string" ? row.work_unit_ref
      : typeof workUnit?.ref === "string" ? workUnit.ref : null,
    artifact_index_ref: typeof row.artifact_index_ref === "string" ? row.artifact_index_ref : null,
    ledger: Array.isArray(row.ledger) ? row.ledger.map(object).flatMap((entry) => {
      const verdict = String(entry.verdict ?? "");
      if (!["met", "shifted", "broken", "new"].includes(verdict)) return [];
      return [{
        ref: String(entry.ref ?? ""),
        verdict: verdict as "met" | "shifted" | "broken" | "new",
        one_line: String(entry.one_line ?? ""),
        evidence_ref: typeof entry.evidence_ref === "string" ? entry.evidence_ref : null,
        card_ref: typeof entry.card_ref === "string" ? entry.card_ref : null,
        acked: entry.acked === true,
        at: String(entry.at ?? ""),
      }];
    }) : [],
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

export type ExperienceResource = "projects" | "areas" | "goals" | "focus" | "workitems"
  | "team" | "team_resources" | "team_drafts" | "cron" | "desk" | "notebook"
  | "memory" | "activity" | "records" | "storage" | "infra" | "pending";

export async function assembleAuthorityReadSet(
  options: TunnelOptions,
  founder: boolean,
  requested?: ReadonlySet<ExperienceResource>,
): Promise<AuthorityReadSet> {
  const sources: Record<string, SourceStatus> = {};
  const take = (name: ExperienceResource) => requested == null || requested.has(name);
  const [projectDoc, areaDoc, goalDoc, focusDoc, workitemDoc, pendingDoc, rosterDoc, resourceDoc, draftDoc,
    scheduleDoc, deskDoc, notebookDoc, memoryDoc, activityDoc, recordDoc, storageDoc, infraDoc] = await Promise.all([
    take("projects") ? probe(sources, "projects", () => fetchOcApp("/v1/projects", options)) : Promise.resolve(null),
    take("areas") ? probe(sources, "areas", () => fetchOcApp("/v1/areas", options)) : Promise.resolve(null),
    take("goals") ? probe(sources, "goals", () => fetchOcApp("/v1/goals", options)) : Promise.resolve(null),
    take("focus") ? probe(sources, "focus", () => fetchOcApp("/v1/focus", options)) : Promise.resolve(null),
    take("workitems") ? probe(sources, "workitems", () => fetchOcApp("/v1/workitems", options)) : Promise.resolve(null),
    take("pending") ? probe(sources, "pending", () => fetchOcApp("/v1/execution/pending?limit=200", options)) : Promise.resolve(null),
    take("team") ? probe(sources, "team", () => fetchOcApp("/v1/team/roster", options)) : Promise.resolve(null),
    take("team_resources") ? probe(sources, "team_resources", () => fetchOcApp("/v1/team/resources", options)) : Promise.resolve(null),
    founder && take("team_drafts")
      ? probe(sources, "team_drafts", () => fetchOcApp("/v1/team/drafts", options))
      : Promise.resolve(null),
    founder && take("cron")
      ? probe(sources, "cron", () => fetchOcApp("/v1/schedule/list", options))
      : Promise.resolve(null),
    take("desk") ? probe(sources, "desk", () => fetchOcApp("/v1/desk/list?path=&limit=200", options)) : Promise.resolve(null),
    take("notebook") ? probe(sources, "notebook", () => fetchOcApp("/v1/notebook/list?limit=300", options)) : Promise.resolve(null),
    take("memory") ? probe(sources, "memory", () => fetchOcApp("/v1/memory/list", options)) : Promise.resolve(null),
    take("activity") ? probe(sources, "activity", async () => {
      const [panorama, candidates] = await Promise.all([
        fetchOcApp("/v1/activity/query?view=panorama", options),
        fetchOcApp("/v1/activity/query?view=candidates", options),
      ]);
      return { ...object(panorama), candidates: rows(candidates, "candidates") };
    }) : Promise.resolve(null),
    take("records") ? probe(sources, "records", () => fetchOcApp("/v1/receipts?limit=200", options)) : Promise.resolve(null),
    take("storage") ? probe(sources, "storage", () => fetchOcApp("/v1/storage/health", options)) : Promise.resolve(null),
    take("infra") ? probe(sources, "infra", () => fetchOcApp("/v1/operations/catalog", options)) : Promise.resolve(null),
  ]);
  const rawProjects = rows(projectDoc, "projects");
  if (sources.projects?.ok) sources.projects.state = rawProjects.length ? "ok" : "empty";
  const areaRows = rows(areaDoc, "areas");
  if (sources.areas?.ok) sources.areas.state = areaRows.length ? "ok" : "empty";
  const goalRows = rows(goalDoc, "goals");
  if (sources.goals?.ok) sources.goals.state = goalRows.length ? "ok" : "empty";
  // Project intent graphs are detail resources and are fetched only when a
  // project workspace opens its Intent tab.
  const intentPairs: readonly (readonly [string, unknown])[] = [];
  sources.project_intents = {
    ok: projectDoc != null,
    state: projectDoc == null ? "unavailable" : "empty",
    fetched_at: now(),
    error: projectDoc == null ? "project_source_unavailable" : null,
  };
  const rawWorkitems = rows(workitemDoc, "workitems");
  if (sources.workitems?.ok) sources.workitems.state = rawWorkitems.length ? "ok" : "empty";
  const workitems = rawWorkitems.map(normalizeWorkItem);
  const pending = rows(pendingDoc, "pending") as unknown as NonNullable<AuthorityReadSet["pending"]>;
  if (sources.pending?.ok) sources.pending.state = pending.length ? "ok" : "empty";
  const boards = [...new Set(rawWorkitems.flatMap((row) => {
    const ref = object(row.runtime).board_ref;
    return typeof ref === "string" && ref.startsWith("kanban://") ? [ref.slice("kanban://".length)] : [];
  }))];
  let failedBoards = 0;
  let boardResults: ReturnType<typeof projectBoard>[] = [];
  if (boards.length) {
    try {
      const query = new URLSearchParams({ boards: boards.join(","), limit: "500" });
      const batch = await fetchOcApp(`/v1/work-plan/boards?${query}`, options);
      boardResults = rows(batch, "boards").map((entry) =>
        projectBoard(String(entry.board ?? ""), entry, { events: [] }, { pending: [] }));
    } catch {
      failedBoards = boards.length;
    }
  }
  sources.boards = {
    ok: workitemDoc != null && failedBoards === 0,
    state: workitemDoc == null ? "unavailable"
      : failedBoards === 0 ? (boardResults.length ? "ok" : "empty")
      : boardResults.length ? "partial" : "unavailable",
    fetched_at: now(),
    error: workitemDoc == null ? "workitem_source_unavailable"
      : failedBoards === 0 ? null : `${failedBoards}_board_sources_unavailable`,
  };
  // Subgraphs are detail resources. The work list never performs one request
  // per WorkItem; `/api/work-items/:id` reads exactly one graph on demand.
  const boardGraphs: CardGraph[] = [];
  sources.board_graphs = {
    ok: workitemDoc != null,
    state: workitemDoc == null ? "unavailable"
      : "empty",
    fetched_at: now(),
    error: workitemDoc == null ? "workitem_source_unavailable" : null,
  };
  const boardSummary = Object.assign({}, ...boardResults.map((result) => result.summary));
  const allBoardsUnavailable = boards.length > 0 && failedBoards > 0 && boardResults.length === 0;
  const team = projectTeam(rosterDoc, resourceDoc, draftDoc);
  const rosterRows = rows(rosterDoc, "roles");
  const resourceRows = rows(resourceDoc, "resources");
  const draftRows = rows(draftDoc, "drafts");
  if (sources.team?.ok) sources.team.state = rosterRows.length ? "ok" : "empty";
  if (sources.team_resources?.ok) sources.team_resources.state = resourceRows.length ? "ok" : "empty";
  if (sources.team_drafts?.ok) sources.team_drafts.state = draftRows.length ? "ok" : "empty";
  const focus = object(focusDoc);
  if (sources.focus?.ok) sources.focus.state = focus.main_thread || (Array.isArray(focus.week_top) && focus.week_top.length) ? "ok" : "empty";
  const schedule = object(scheduleDoc);
  const cronRows = Array.isArray(schedule.jobs) ? schedule.jobs.map(object) : [];
  if (sources.cron?.ok) sources.cron.state = cronRows.length ? "ok" : "empty";
  const desk = object(deskDoc);
  const deskEntries = rows(deskDoc, "entries");
  if (sources.desk?.ok) sources.desk.state = deskEntries.length ? "ok" : "empty";
  const notebookEntries = rows(notebookDoc, "entries");
  if (sources.notebook?.ok) sources.notebook.state = notebookEntries.length ? "ok" : "empty";
  const memoryEntries = rows(memoryDoc, "entries");
  if (sources.memory?.ok) sources.memory.state = memoryEntries.length ? "ok" : "empty";
  const cronStates = new Set(["idle", "running", "disabled", "error", "unknown"]);
  const validRecordTypes = new Set(["answer", "change", "run", "task", "workitem"]);
  const validOutcomes = new Set(["answered", "degraded", "applied", "staged", "completed", "accepted", "failed", "canceled", "rejected"]);
  const records = rows(recordDoc, "records").flatMap((entry): SourceRecord[] => {
    const type = String(entry.type ?? "");
    const outcome = String(entry.outcome ?? "");
    if (!validRecordTypes.has(type) || !validOutcomes.has(outcome)) return [];
    return [{
      schema_version: 1,
      receipt_id: String(entry.receipt_id ?? ""),
      type: type as SourceRecord["type"],
      timestamp: String(entry.timestamp ?? ""),
      actor: String(entry.actor ?? ""),
      target_refs: Array.isArray(entry.target_refs) ? entry.target_refs.map(String) : [],
      outcome: outcome as SourceRecord["outcome"],
      evidence_refs: Array.isArray(entry.evidence_refs) ? entry.evidence_refs.map(String) : [],
      ...(typeof entry.memory_ref === "string" ? { memory_ref: entry.memory_ref } : {}),
    }];
  });
  if (sources.records?.ok) sources.records.state = records.length ? "ok" : "empty";
  const storage = object(storageDoc);
  if (storageDoc != null && storage.available !== true) {
    sources.storage = { ok: false, state: "unavailable", fetched_at: now(), error: "receipt_unavailable" };
  } else if (sources.storage?.ok && storage.stale === true) {
    sources.storage.state = "partial";
  }
  const infra = object(infraDoc);
  const infraBuckets = object(infra.buckets) as AuthorityReadSet["infra"]["buckets"];
  const infraAtoms = Object.values(infraBuckets).flat();
  if (sources.infra?.ok) sources.infra.state = infraAtoms.length ? "ok" : "empty";
  sources.health = infra.health_available === true
    ? { ok: true, state: "ok", fetched_at: now(), error: null }
    : { ok: false, state: "unavailable", fetched_at: now(), error: "health_receipt_unavailable" };
  const runs = boardResults.flatMap((result) => result.details.flatMap((detail) => {
    const cards = [
      ...detail.columns.running.map((card) => ({ card, status: "running" as const })),
      ...detail.columns.blocked.map((card) => ({ card, status: "blocked" as const })),
      ...[...detail.columns.ready, ...detail.columns.todo, ...detail.columns.triage]
        .map((card) => ({ card, status: "ready" as const })),
    ];
    return cards.map(({ card, status }) => {
      const last = [...detail.recent_events].reverse().find((event) => String(event.card) === String(card.id));
      return {
        board: detail.board,
        card_id: card.id,
        run_id: card.run_id,
        title: card.title,
        assignee: card.assignee,
        status,
        holder: status === "blocked" ? "human" as const
          : card.assignee ? "system" as const : "unknown" as const,
        depends_on: [],
        unlocks: [],
        last_event: last ? { id: last.id, kind: last.kind, created_at: last.created_at } : null,
      };
    });
  }));
  return {
    schema_version: 1,
    observed_at: now(),
    sources,
    focus: {
      main_thread: typeof focus.main_thread === "string" ? focus.main_thread : "",
      week_top: Array.isArray(focus.week_top) ? focus.week_top.map(String) : [],
      not_doing: Array.isArray(focus.not_doing) ? focus.not_doing.map(String) : [],
    },
    // Native pending rows already become actionable HITL messages in the
    // projection. Re-emitting a derived decision for the same row would put
    // two cards for one human decision in Today's inbox.
    decision_queue: [],
    work_pipeline: { board: null, cursor: 0, ready: [], running: [], blocked: [], recent_events: [] },
    ...(workitemDoc == null ? {} : {
      workitems,
      ...(allBoardsUnavailable ? {} : { runs }),
    }),
    ...(pendingDoc == null ? {} : { pending }),
    records: recordDoc == null ? undefined : records,
    ...(workitemDoc == null ? { boards: null } : allBoardsUnavailable ? {
      boards: null,
      board_graphs: boardGraphs,
    } : {
      boards: boardSummary,
      boards_detail: boardResults.flatMap((result) => result.details),
      board_graphs: boardGraphs,
    }),
    cron: scheduleDoc == null ? undefined : cronRows.map((job) => {
      const candidate = job.enabled === false ? "disabled" : String(job.state ?? "unknown");
      return {
        id: String(job.id ?? ""), name: String(job.name ?? ""), schedule: String(job.schedule ?? ""),
        schedule_display: typeof job.schedule_display === "string" ? job.schedule_display : null,
        enabled: job.enabled !== false,
        state: (cronStates.has(candidate) ? candidate : "unknown") as "idle" | "running" | "disabled" | "error" | "unknown",
        next_run_at: typeof job.next_run_at === "string" ? job.next_run_at : null,
        last_run_at: typeof job.last_run_at === "string" ? job.last_run_at : null,
        last_status: typeof job.last_status === "string" ? job.last_status : null,
        last_error: typeof job.last_error === "string" ? job.last_error : null,
        profile: typeof job.profile === "string" ? job.profile : null,
        model: typeof job.model === "string" ? job.model : null,
        provider: typeof job.provider === "string" ? job.provider : null,
        skills: Array.isArray(job.skills) ? job.skills.map(String).slice(0, 32) : [],
        deliver: typeof job.deliver === "string" ? job.deliver : null,
        repeat: typeof job.repeat === "boolean" ? job.repeat : null,
        no_agent: job.no_agent === true,
        has_prompt: typeof job.prompt === "string" && job.prompt.length > 0,
        has_script: typeof job.script === "string" && job.script.length > 0,
      };
    }),
    cost: {},
    health: {
      components: infraAtoms.map((atom) => ({
        name: atom.name,
        layer: atom.layer,
        area: atom.domain,
        critical: atom.critical,
        state: atom.health,
        detail: atom.health_detail,
      })),
      summary: {
        total: infraAtoms.length,
        red: infraAtoms.filter((atom) => atom.health === "red").length,
        critical_red: infraAtoms.filter((atom) => atom.health === "red" && atom.critical).length,
      },
    },
    infra: {
      buckets: infraBuckets,
      findings: Array.isArray(infra.findings) ? infra.findings.map(String) : [],
    },
    projects: rawProjects as unknown as AuthorityReadSet["projects"],
    ...(areaDoc == null ? {} : { areas: areaRows as unknown as NonNullable<AuthorityReadSet["areas"]> }),
    ...(goalDoc == null ? {} : { goals: goalRows as unknown as NonNullable<AuthorityReadSet["goals"]> }),
    memory: memoryDoc == null ? null : {
      global: memoryEntries.filter((entry) => entry.scope === "global") as NonNullable<AuthorityReadSet["learning"]["notebook"]>,
      projects: memoryEntries.filter((entry) => entry.scope === "project") as NonNullable<AuthorityReadSet["learning"]["notebook"]>,
      current: null,
    },
    desk: deskDoc == null ? null : {
      root_ref: typeof desk.ref === "string" ? desk.ref : "",
      entries: deskEntries.map((entry) => ({
        ref: typeof entry.ref === "string" ? entry.ref : undefined,
        name: typeof entry.name === "string" ? entry.name : undefined,
        kind: entry.kind === "file" || entry.kind === "directory" ? entry.kind : undefined,
        size: typeof entry.size === "number" ? entry.size : undefined,
        mtime: typeof entry.mtime_ns === "number" ? entry.mtime_ns : undefined,
        mime: typeof entry.mime_type === "string" ? entry.mime_type : null,
      })),
      truncated: desk.truncated === true,
    },
    storage: storageDoc == null ? null : storage as unknown as NonNullable<AuthorityReadSet["storage"]>,
    activity: activityDoc == null ? undefined : object(activityDoc) as unknown as NonNullable<AuthorityReadSet["activity"]>,
    project_intents: projectDoc == null ? null : Object.fromEntries(
      intentPairs.filter((entry): entry is NonNullable<typeof entry> => entry != null),
    ) as AuthorityReadSet["project_intents"],
    learning: {
      ...(notebookDoc == null ? {} : { notebook: notebookEntries as NonNullable<AuthorityReadSet["learning"]["notebook"]> }),
    },
    team,
    opportunity: [],
  };
}
