import type { CronJobProjection } from "./board.js";
import type { NotebookIndexEntry } from "./notebook.js";
import type { TeamGraphVersion } from "./team-tree.js";

/**
 * Ephemeral responses read from OC App authorities and composed by Panel.
 *
 * There is no bus export file: Panel reads OC App
 * synchronously, and the public side holds no durable copy of private data.
 *
 * This is not a browser page contract. It is an ephemeral authority read set;
 * It is a metadata-only read set organized by truth source; browser contracts
 * are organized by route and user task. The
 * conversion between them happens in project.ts, exactly where context
 * compilation takes place.
 */

export interface SourceStatus {
  ok: boolean;
  state?: "ok" | "empty" | "partial" | "unavailable" | "error";
  fetched_at?: string | null;
  error?: string | null;
}

export interface AuthorityReadSet {
  schema_version: number;
  observed_at: string;
  sources: Record<string, SourceStatus>;

  focus: {
    main_thread?: string; week_top?: string[]; not_doing?: string[];
    mainline_ref?: string; weekly_refs?: string[];
  };

  /**
   * Active card/run/event metadata from the board. Absent means the source
   * failed or is on an older version; `[]` confirms there are none. Bodies,
   * results, and event payloads are never in this contract.
   */
  /** P5 metadata-only receipt index. Missing = source unavailable or private side not upgraded. */
  records?: SourceRecord[];
  /**
   * A read-only projection of scheduled jobs. prompt/script bodies are already
   * blocked by Brain's constructive allowlist; only scheduling facts and
   * presence flags reach here.
   *
   * Absent means unreachable; `[]` confirms there are none.
   */
  cron?: CronJobProjection[];
  scheduler?: SchedulerProjection;
  /**
   * Per-board card status plus a time dimension.
   *
   * `null` means unreachable, `{}` confirms there are none, absent means an
   * older private side. The three are distinct, and the projection layer uses
   * them to decide between 0 and null.
   */
  boards?: Record<string, BoardState> | null;
  /** `findings` means a sick declaration (go edit YAML); `buckets[].health`
  means a sick service (go restart it). Different fixes, kept apart. */
  infra: { buckets: Record<string, InfraAtom[]>; findings?: string[] };
  projects: ProjectRecord[];
  /**
   * Per-project intent graph index, keyed by project slug (ADR 0109).
   *
   * Absent or `null` means the whole source is unreachable; `{}` means it was
   * queried and no project's graph could be read (an unbound store lands here);
   * a slug missing from a present record means that one project is unreadable.
   * An entry with `nodes: []` is the only shape meaning "confirmed empty".
   */
  project_intents?: Record<string, ProjectIntentGraph> | null;
  /** Receipt-only Storage administration health; Doctor is never run by page requests. */
  storage?: StorageHealthProjection | null;
  learning: { notebook?: NotebookIndexEntry[] };
  team: {
    roster: IndexEntry[];
    /**
     * A trimmed projection of the private-side resource portal. It may leave
     * the private side because it is all team declarations (role duties,
     * resource lists, bindings), the same class as the already-approved team
     * bundle export — no memory bodies, no conversation, no credentials. A
     * failed source leaves it absent, showing unavailable rather than falling
     * back to a shallow role count.
     */
    portal?: TeamPortalRaw;
  };
  opportunity: unknown[];
}

export interface SchedulerProjection {
  provider: string;
  instance_id: string;
  lifecycle: string;
  state: "ready" | "degraded" | "unavailable";
  timezone: string;
  ticker_alive: boolean;
  last_tick_at: number | null;
  running_count: number;
}

/**
 * One Project Intent node, index row only (ADR 0109).
 *
 * `body` is deliberately absent and must stay absent: it is the node's prose,
 * and putting it here would broadcast every node's full text on every page query
 * refresh — the same failure the notebook contract already rules out. Bodies
 * travel one node at a time through the on-demand read endpoint.
 */
export interface ProjectIntentNode {
  /** `project-intent://<project>/<node-id>`; the id prefix encodes the kind. */
  ref: string;
  kind: "intent" | "constraint" | "assumption" | "decision" | "evidence";
  state: "proposed" | "accepted" | "rejected" | "superseded" | "archived";
  title: string;
  /** Assumption-only. An `unknown` or `refuted` premise is the single most
  decision-worthy thing on this surface. */
  truth?: "unknown" | "supported" | "refuted";
  /** Intent-only. */
  refinement_mode?: "all" | "any";
  /** Display order among siblings; expresses neither dependency nor authority. */
  ordinal?: number;
  /** Server-side CAS version, starting at 1. */
  revision?: number;
}

export interface ProjectIntentEdge {
  source: string;
  relation: "refined_by" | "constrained_by" | "supported_by" | "conflicts_with" | "supersedes";
  target: string;
}

/**
 * One Project's intent graph index (ADR 0109) — what this project is trying to
 * approach, which boundaries are inviolable, which judgements are still only
 * premises, and which decisions have taken effect.
 *
 * Declaration-write proposals use a separate command contract and never enter
 * this metadata graph.
 *
 * A project **missing from the containing record** means its graph could not be
 * read (unreachable source, unbound store, or out of scope). An entry present
 * with `nodes: []` means the authority confirms this project has no intent
 * nodes. The two must render differently: showing "unreadable" as "has no
 * intent" is the same class of lie as reporting an unwired board as zero cards.
 */
export interface ProjectIntentGraph {
  project_ref: string;
  fingerprint: string;
  nodes: ProjectIntentNode[];
  edges: ProjectIntentEdge[];
  /** Accepted intents nothing else refines — the roots to render the tree from. */
  root_intents: string[];
  /** Graph self-check failures: cycles, cross-project edges, illegal target kinds. */
  errors: string[];
}

export interface StorageHealthItem {
  available: boolean;
  ok: boolean | null;
  metrics: Record<string, boolean | number>;
  /** Optional Cockpit target chosen by the storage authority, never inferred from metrics. */
  target_ref?: string;
}

export interface StorageHealthProjection {
  available: boolean;
  stale: boolean;
  generated_at: string | null;
  age_seconds: number | null;
  ok: boolean | null;
  items: Record<string, StorageHealthItem>;
  summary: { total: number; healthy: number; unhealthy: number; unavailable: number };
}

export interface RunnerNodeSource {
  runner_id: string;
  driver: string;
  executor: string;
  hand_ref: string;
  projects: string[];
  capacity: number;
  active: number;
  health: "ok" | "degraded" | "blocked" | "unknown";
  renew_errors: number;
  last_error: string;
  last_seen: string | null;
  online: boolean;
}

/**
 * 一个席位在图上的一行。
 *
 * `freshness` 有三态而没有布尔：`stale` 的意思是「说不准」，不是「离线」——
 * 两者 justify 的动作不同，而只有前者是这里能诚实给出的。`known` 是消费者唯一
 * 该分支的字段。
 *
 * 声明了却从没上报过的席位**也在这张表里**（`node_id: null`、`freshness:
 * "unknown"`）：那正是最值得看见的一行，只列上报过的会恰好把它藏起来。
 */
/** A subset of the resource portal data: only the four lenses that land on
 the public panel (directory/matrix/roster/checkup). */
export interface TeamPortalRaw {
	  stats?: {
	    resources?: number;
	    roles?: number;
	    by_kind?: Record<string, number>;
	    marketplaces?: number;
	    orphans?: number;
	    thin_roles?: number;
	    pending_drafts?: number;
	  };
	  roles?: TeamRoleRaw[];
	  resources?: TeamResourceRaw[];
	  drafts?: TeamResourceDraftRaw[];
	  ops?: TeamOpsRaw;
	  health?: {
    orphans?: string[];
    thin_roles?: { name: string; len: number }[];
    no_desc?: string[];
    dup_desc?: string[];
  };
}

export interface TeamOpsRaw {
  providers?: Array<Record<string, unknown>>;
  runs?: Array<Record<string, unknown>>;
  routines?: Array<Record<string, unknown>>;
  tasksets?: Array<Record<string, unknown>>;
  stats?: { candidates?: number; active_routines?: number; reviewed_tasksets?: number };
}

export interface TeamResourceDraftRaw {
  draft_id: string;
  kind: string;
  status?: string;
  source?: string;
  created_at?: string | null;
  created_by?: string | null;
  project?: string | null;
  role?: string | null;
  title?: string;
  reason?: string;
  effect?: string;
  name?: string | null;
  target_scope?: string | null;
  targets?: { layer?: string; path?: string; object_ref?: string }[];
  legacy?: Record<string, unknown>;
}

export interface TeamRoleRaw {
  name: string;
  graph_version?: TeamGraphVersion;
  division?: string;
  hand?: string;
  project?: string;
  is_orchestrator?: boolean;
  does?: string;
  /** kind → resource names, already resolved by the private-side selector
  engine; the frontend never reimplements binding logic. */
  resources?: Record<string, string[]>;
}

export interface TeamResourceRaw {
  name: string;
  kind?: string;
  does?: string | null;
  source?: string | null;
  labels?: Record<string, unknown>;
  consumers?: string[];
  consumers_direct?: string[];
  consumers_inherited?: string[];
  consumer_count?: number;
  health?: string[];
}

export interface SourceRecord {
  schema_version: 1;
  receipt_id: string;
  type: "answer" | "change" | "run" | "task";
  timestamp: string;
  actor: string;
  target_refs: string[];
  outcome: "answered" | "degraded" | "applied" | "staged" | "completed" | "accepted" | "failed" | "canceled" | "rejected";
  evidence_refs: string[];
  resource_ref?: string;
}

/**
 * One board's status: only card ids and timestamps. The project channel needs
 * how many cards and how long since movement, not who is doing what — that is
 * the board's own surface.
 */
export interface BoardState {
  running: string[];
  blocked: string[];
  ready: string[];
  /** When the oldest still-blocked card was blocked. `null` if none. */
  oldest_blocked_at?: string | null;
  /** This board's last event time, the only signal for "how long since
  movement" (cards carry no timestamp themselves). `null` if none. */
  last_move_at?: string | null;
}

export interface HealthComponent {
  name: string;
  layer?: string;
  area?: string;
  critical: boolean;
  state: "ok" | "red" | "skip" | "unknown";
  detail?: string;
}

/** A capability atom, trimmed through Brain's egress allowlist. */
export interface InfraAtom {
  name: string;
  ref: string;
  title?: string;
  description?: string;
  category: "machine" | "mechanism" | "hardware" | "account";
  domain?: string; // scheduling | knowledge-storage | io-access | routing | runtime-substrate
  layer?: string;
  platform?: string;
  engine?: string;
  machine_ref?: string;
  status?: "active" | "planned" | "offline" | "retired";
  modes?: ("interactive" | "headless" | "service")[];
  declared_in?: string;
  recover_how?: string;
  presence: boolean;
  health: "ok" | "red" | "skip" | "unknown";
  health_detail?: string;
  critical: boolean;
  freshness_hours?: number;
  /**
   * Per-assertion detail. `health_detail` is the aggregated one-liner, and with
   * two assertions on one object it becomes a long string a person cannot pick
   * apart to see which one is red — the exact information that decides what to
   * fix.
   */
  expectations?: InfraExpectation[];
  /** Which capabilities this red disables, the reverse of the backed_by edge. */
  impacted_capabilities?: string[];
}

/** An assertion about one infra object. `severity` lives on the assertion, not
 the node — whether it should wake someone is a property of the assertion. */
export interface InfraExpectation {
  name: string;
  severity: "critical" | "warn";
  state: "ok" | "red" | "skip" | "unknown";
  detail: string;
  /** `declared` comes from the expectations file; `derived` comes from a node's
  own doctor field. */
  source: "declared" | "derived";
}

/** The project identity index. */
export interface ProjectRecord {
  slug: string;
  /** Archived declarations remain resolvable tombstones but never enter live views. */
  status?: "active" | "paused" | "archived";
  title?: string;
  remote: boolean;
  exposure: "private" | "public";
  /** The project declaration's description — the declaration layer's sole
  routing surface. */
  description?: string;
  /** A Project may live below one parent Project. This hierarchy replaces Scope/Area. */
  parent?: string;
  /** Mandatory behavior contracts resolved to Team Roles. */
  types?: string[];
  /** Flat, inert classification with no Role behavior. */
  tags?: string[];
  /**
   * Instances this project is currently using (cron/workflow/hand). Absent
   * when the authority query has not produced it, so a project card falls back to
   * showing only board counts rather than fabricating data.
   */
  instances?: {
    kind: string; name: string; state: string; detail?: string;
    /** Optional stable semantic target supplied by the runtime authority. */
    ref?: string;
    /** Last activity time, one input to the checkup's idle-days calculation.
    `null` when unavailable. */
    last_active_at?: string | null;
  }[];
}

export interface IndexEntry {
  name?: string;
  slug?: string;
  bytes?: number;
  remote?: boolean;
  [k: string]: unknown;
}
