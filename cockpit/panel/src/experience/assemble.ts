import type { SourceRecord, AuthorityReadSet, SourceStatus } from "../../../contract/authority-read.js";
import { fetchOcApp, type TunnelOptions } from "../tunnel.js";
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

export type ExperienceResource = "projects" | "areas" | "goals" | "focus"
  | "team" | "team_resources" | "team_drafts" | "team_ops" | "cron" | "desk" | "notebook"
  | "memory" | "records" | "storage" | "infra";

export async function assembleAuthorityReadSet(
  options: TunnelOptions,
  permissions: ReadonlySet<string>,
  requested?: ReadonlySet<ExperienceResource>,
): Promise<AuthorityReadSet> {
  const sources: Record<string, SourceStatus> = {};
  const take = (name: ExperienceResource) => requested == null || requested.has(name);
  const [projectDoc, areaDoc, goalDoc, focusDoc, rosterDoc, resourceDoc, draftDoc, teamOpsDoc,
    scheduleDoc, deskDoc, notebookDoc, memoryDoc, recordDoc, storageDoc, infraDoc] = await Promise.all([
    take("projects") ? probe(sources, "projects", () => fetchOcApp("/v1/projects", options)) : Promise.resolve(null),
    take("areas") ? probe(sources, "areas", () => fetchOcApp("/v1/areas", options)) : Promise.resolve(null),
    take("goals") ? probe(sources, "goals", () => fetchOcApp("/v1/goals", options)) : Promise.resolve(null),
    take("focus") ? probe(sources, "focus", () => fetchOcApp("/v1/focus", options)) : Promise.resolve(null),
    take("team") ? probe(sources, "team", () => fetchOcApp("/v1/team/roster", options)) : Promise.resolve(null),
    take("team_resources") ? probe(sources, "team_resources", () => fetchOcApp("/v1/team/resources", options)) : Promise.resolve(null),
    permissions.has("team.govern") && take("team_drafts")
      ? probe(sources, "team_drafts", () => fetchOcApp("/v1/team/drafts", options))
      : Promise.resolve(null),
    permissions.has("team.optimize") && take("team_ops")
      ? probe(sources, "team_ops", () => fetchOcApp("/v1/team/ops/overview", options))
      : Promise.resolve(null),
    permissions.has("schedule.manage") && take("cron")
      ? probe(sources, "cron", () => fetchOcApp("/v1/schedule/list", options))
      : Promise.resolve(null),
    take("desk") ? probe(sources, "desk", () => fetchOcApp("/v1/desk/list?path=&limit=200", options)) : Promise.resolve(null),
    take("notebook") ? probe(sources, "notebook", () => fetchOcApp("/v1/notebook/list?limit=300", options)) : Promise.resolve(null),
    take("memory") ? probe(sources, "memory", () => fetchOcApp("/v1/memory/list", options)) : Promise.resolve(null),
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
  if (take("projects")) {
    sources.project_intents = {
      ok: projectDoc != null,
      state: projectDoc == null ? "unavailable" : "empty",
      fetched_at: now(),
      error: projectDoc == null ? "project_source_unavailable" : null,
    };
  }
  const team = projectTeam(rosterDoc, resourceDoc, draftDoc, teamOpsDoc);
  const rosterRows = rows(rosterDoc, "roles");
  const resourceRows = rows(resourceDoc, "resources");
  const draftRows = rows(draftDoc, "drafts");
  if (sources.team?.ok) sources.team.state = rosterRows.length ? "ok" : "empty";
  if (sources.team_resources?.ok) sources.team_resources.state = resourceRows.length ? "ok" : "empty";
  if (sources.team_drafts?.ok) sources.team_drafts.state = draftRows.length ? "ok" : "empty";
  if (sources.team_ops?.ok) {
    const opsRows = rows(teamOpsDoc, "runs").length + rows(teamOpsDoc, "routines").length;
    sources.team_ops.state = opsRows ? "ok" : "empty";
  }
  const focus = object(focusDoc);
  if (sources.focus?.ok) sources.focus.state = focus.main_thread || (Array.isArray(focus.week_top) && focus.week_top.length) ? "ok" : "empty";
  const schedule = object(scheduleDoc);
  const cronRows = Array.isArray(schedule.jobs) ? schedule.jobs.map(object) : [];
  const rawScheduler = object(schedule.scheduler);
  if (sources.cron?.ok) sources.cron.state = cronRows.length ? "ok" : "empty";
  const desk = object(deskDoc);
  const deskEntries = rows(deskDoc, "entries");
  if (sources.desk?.ok) sources.desk.state = deskEntries.length ? "ok" : "empty";
  const notebookEntries = rows(notebookDoc, "entries");
  if (sources.notebook?.ok) sources.notebook.state = notebookEntries.length ? "ok" : "empty";
  const memoryEntries = rows(memoryDoc, "entries");
  const memoryCurrent = object(memoryDoc).current;
  if (sources.memory?.ok) sources.memory.state = memoryEntries.length ? "ok" : "empty";
  const cronStates = new Set(["idle", "running", "disabled", "error", "unknown"]);
  const validRecordTypes = new Set(["answer", "change", "run", "task"]);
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
  if (take("infra")) {
    sources.health = infra.health_available === true
      ? { ok: true, state: "ok", fetched_at: now(), error: null }
      : { ok: false, state: "unavailable", fetched_at: now(), error: "health_receipt_unavailable" };
  }
  return {
    schema_version: 1,
    observed_at: now(),
    sources,
    focus: {
      main_thread: typeof focus.main_thread === "string" ? focus.main_thread : "",
      week_top: Array.isArray(focus.week_top) ? focus.week_top.map(String) : [],
      not_doing: Array.isArray(focus.not_doing) ? focus.not_doing.map(String) : [],
      ...(typeof focus.mainline_ref === "string" ? { mainline_ref: focus.mainline_ref } : {}),
      ...(Array.isArray(focus.weekly_refs)
        ? { weekly_refs: focus.weekly_refs.filter((value): value is string => typeof value === "string").slice(0, 32) }
        : {}),
    },
    decision_queue: [],
    work_pipeline: { board: null, cursor: 0, ready: [], running: [], blocked: [], recent_events: [] },
    records: recordDoc == null ? undefined : records,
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
        ...(typeof job.project_ref === "string" ? { project_ref: job.project_ref } : {}),
        ...(typeof job.profile_ref === "string" ? { profile_ref: job.profile_ref } : {}),
        ...(typeof job.last_session_ref === "string" ? { last_session_ref: job.last_session_ref } : {}),
      };
    }),
    scheduler: scheduleDoc == null ? undefined : {
      provider: String(rawScheduler.provider ?? "hermes-cron"),
      instance_id: String(rawScheduler.instance_id ?? "cron"),
      lifecycle: String(rawScheduler.lifecycle ?? "persistent"),
      state: (["ready", "degraded", "unavailable"].includes(String(rawScheduler.state))
        ? String(rawScheduler.state) : "degraded") as "ready" | "degraded" | "unavailable",
      timezone: String(rawScheduler.timezone ?? ""),
      ticker_alive: object(rawScheduler.ticker).alive === true,
      last_tick_at: typeof object(rawScheduler.ticker).last_tick_at === "number"
        ? Number(object(rawScheduler.ticker).last_tick_at) : null,
      running_count: Object.keys(object(rawScheduler.running_here)).length,
    },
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
      current: memoryCurrent != null && typeof memoryCurrent === "object" && !Array.isArray(memoryCurrent)
        ? memoryCurrent as NonNullable<AuthorityReadSet["memory"]>["current"] : null,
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
