import type {
  WorkItemBusinessStatus,
  WorkItemExceptionKind,
  WorkItemExecutionState,
  WorkItemLabels,
} from "./work-item.js";
import type { BoardProjection, CardGraph, CronJobProjection } from "./board.js";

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

  focus: { main_thread?: string; week_top?: string[]; not_doing?: string[] };

  decision_queue: DecisionItem[];
  work_pipeline: WorkPipeline;
  /**
   * Active card/run/event metadata from the board. Absent means the source
   * failed or is on an older version; `[]` confirms there are none. Bodies,
   * results, and event payloads are never in this contract.
   */
  runs?: RunSourceRecord[];
  /** Business WorkItems plus root-graph aggregates. Missing = source unavailable; [] = known empty. */
  workitems?: WorkItemSourceRecord[];
  /** Pending human items. Absent means unreachable; `[]` confirms there is
  nothing waiting on you. See `PendingItemSource`. */
  pending?: PendingItemSource[];
  /** Runner Node 心跳投影。缺省 = 源不可达；[] = 确认没有已登记节点。 */
  runners?: RunnerNodeSource[];
  /**
   * 观测全景：声明的席位 × 在场 × 此刻在做什么，外加存量候选目录。
   *
   * 缺省 = 源不可达（前端渲染源故障），而不是「一个席位都没有」——这块数据存在的
   * 全部意义就是分清「看不见」与「看见了没有」，用空对象占位会把前者说成后者。
   *
   * 与 `runners` 并存而不合并：那一块是 Runner 自己的词汇（`runner_id` / `online`），
   * 已有消费者按它的字段名读；这一块是更宽的问题，且对陈旧一律答 `unknown`。
   */
  activity?: ActivityPanoramaSource;
  /** P5 metadata-only receipt index. Missing = source unavailable or private side not upgraded. */
  records?: SourceRecord[];
  /**
   * Card execution subgraphs: each is a sink card plus every ancestor it
   * depends on.
   *
   * Absent means the source is unreachable (the frontend renders a source
   * failure); `[]` confirms there are none (an empty state). The two differ,
   * the same discipline as `boards`/`goals`. metadata-only: bodies go through
   * an on-demand endpoint, never the snapshot.
   */
  board_graphs?: CardGraph[];
  /**
   * The six-column board: each entry is one board's triage/todo/ready/running/
   * blocked/done. Kept parallel to `work_pipeline` (a single-board, three-
   * column summary), never merged — that is a summary, this is the board a
   * person operates, and losing the triage/todo split would hide which cards
   * were never looked at.
   *
   * Absent means unreachable; `[]` confirms there are none.
   */
  boards_detail?: BoardProjection[];
  /**
   * A read-only projection of scheduled jobs. prompt/script bodies are already
   * blocked by Brain's constructive allowlist; only scheduling facts and
   * presence flags reach here.
   *
   * Absent means unreachable; `[]` confirms there are none.
   */
  cron?: CronJobProjection[];
  /**
   * Per-board card status plus a time dimension. `work_pipeline` was a
   * single-board snapshot, so only the one project matching it got real
   * numbers while every other project's counts were indistinguishable from
   * unknown. This lets the projection layer pull each project's own board.
   *
   * `null` means unreachable, `{}` confirms there are none, absent means an
   * older private side. The three are distinct, and the projection layer uses
   * them to decide between 0 and null.
   */
  boards?: Record<string, BoardState> | null;
  cost: Record<string, unknown>;
  health: { components: HealthComponent[]; summary?: { total: number; red: number; critical_red: number } };
  /** `findings` means a sick declaration (go edit YAML); `buckets[].health`
  means a sick service (go restart it). Different fixes, kept apart. */
  infra: { buckets: Record<string, InfraAtom[]>; findings?: string[] };
  projects: ProjectRecord[];
  /**
   * Area declarations, the truth source of attention quotas. The denominator
   * lives here, not on goals.
   *
   * Absent means the source failed (the cockpit shows unavailable, never a
   * degraded view); `[]` confirms there are none, the same discipline as
   * elsewhere.
   */
  areas?: AreaRecord[];
  /**
   * Goal declarations.
   *
   * Absent means the source failed; `[]` confirms there are none.
   */
  goals?: GoalRecord[];
  /** First-class Authority metadata. null = source unavailable; bodies never enter this shape. */
  memory?: MemoryProjection | null;
  desk?: DeskProjection | null;
  /**
   * Per-project intent graph index, keyed by project slug (ADR 0109).
   *
   * Absent or `null` means the whole source is unreachable; `{}` means it was
   * queried and no project's graph could be read (an unbound store lands here);
   * a slug missing from a present record means that one project is unreadable.
   * An entry with `nodes: []` is the only shape meaning "confirmed empty".
   */
  project_intents?: Record<string, ProjectIntentGraph> | null;
  /** Receipt-only Storage administration health; Doctor is never run by snapshot requests. */
  storage?: StorageHealthProjection | null;
  /** `memory` remains optional for one compatibility release of old fixtures. */
  learning: { memory?: IndexEntry[]; notebook?: IndexEntry[]; resources?: IndexEntry[] };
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

export interface MemoryProjection {
  global: IndexEntry[];
  projects: IndexEntry[];
  current: IndexEntry | null;
}

/**
 * One Project Intent node, index row only (ADR 0109).
 *
 * `body` is deliberately absent and must stay absent: it is the node's prose,
 * and putting it here would broadcast every node's full text on every snapshot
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

export interface DeskProjection {
  root_ref: string;
  entries: Array<{
    ref?: string; name?: string; kind?: "file" | "directory";
    size?: number; mtime?: number; mime?: string | null;
  }>;
  truncated: boolean;
}

export interface StorageHealthItem {
  available: boolean;
  ok: boolean | null;
  metrics: Record<string, boolean | number>;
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
export interface ActivitySeatSource {
  node_id: string | null;
  kind: "runner" | "interactive" | null;
  engine: string | null;
  title: string | null;
  hand_ref: string | null;
  machine_ref: string | null;
  /** 交互席位此刻所在项目（来自 `.oc/project` 锚）；Runner 恒为 null。 */
  project: string | null;
  /** Runner 的**允许清单**，不是「正在做什么」。两者刻意不同名。 */
  projects: string[];
  capacity: number;
  active: number;
  health: "ok" | "degraded" | "blocked" | "unknown";
  freshness: "fresh" | "stale" | "unknown";
  known: boolean;
  last_seen: string | null;
  age_seconds: number | null;
  last_error: string;
  /** 上报了但 Infra 没声明过的席位。报出来而不是丢掉——该被注意到。 */
  undeclared: boolean;
  doing: ActivityJobSource[];
}

export interface ActivityJobSource {
  card_ref: string | null;
  project: string | null;
  state: string | null;
  role: string | null;
}

/** 已接入项目最近真的被动过的证据（声明层答不了这个问题）。 */
export interface ActivityProjectPulseSource {
  project: string;
  sessions: number;
  turns: number;
  machines: string[];
  last_at: string | null;
}

/** 有真实 agent 活动、但还不是 OC 项目的目录。一次差集，不是一张存起来的清单。 */
export interface ActivityCandidateSource {
  machine: string;
  machine_ref: string | null;
  repo_root: string;
  sessions: number;
  turns: number;
  engines: string[];
  first_at: string | null;
  last_at: string | null;
  /** 候选会话的首句人类输入（≤200 字）。已接入项目的行恒为空。 */
  head_line: string;
}

export interface ActivityPanoramaSource {
  at: string | null;
  seats: ActivitySeatSource[];
  projects: ActivityProjectPulseSource[];
  candidates: ActivityCandidateSource[];
  unknown_seats: number;
}

export interface WorkItemSourceRecord {
  /** Stable aggregate ref and CAS revision. Older sources may omit them. */
  ref?: string | null;
  revision?: number | null;
  id: string;
  project_ref: string;
  title: string;
  objective: string;
  goal_refs: string[];
  success_criteria: string[];
  constraints: string[];
  labels: WorkItemLabels;
  business_status: WorkItemBusinessStatus;
  execution_state: WorkItemExecutionState;
  execution_summary: {
    total: number | null;
    done: number | null;
    running: number | null;
    blocked: number | null;
    ready: number | null;
    complete: boolean;
  };
  current_role_refs: string[] | null;
  current_hand_refs: string[] | null;
  exceptions: Array<{ kind: WorkItemExceptionKind; count: number; summary: string }>;
  work_unit_ref: string | null;
  artifact_index_ref: string | null;
  ledger?: Array<{
    ref: string;
    verdict: "met" | "shifted" | "broken" | "new";
    one_line: string;
    evidence_ref?: string | null;
    card_ref?: string | null;
    acked?: boolean | null;
    at: string;
  }>;
  coordinator_role_ref: string | null;
  required_role_refs: string[];
  allowed_role_refs: string[];
  preferred_hand_refs: string[];
  allowed_hand_refs: string[];
  workflow_ref: string | null;
  root_card_ref: string | null;
  /** The Backlog board corresponding one-to-one with a Context Work Unit. */
  board_ref?: string | null;
  execution_surface_ref: string | null;
  created_by_ref: string | null;
  created_at: string | null;
  updated_at: string | null;
}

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
	  health?: {
    orphans?: string[];
    thin_roles?: { name: string; len: number }[];
    no_desc?: string[];
    dup_desc?: string[];
  };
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

export interface DecisionItem {
  id: string;
  kind: string; // blocked | hard_gate | ...
  severity: string; // high | medium | low
  summary: string;
  evidence_ref?: string;
  action_ref?: string;
  guide?: string;
  /**
   * Once the queue derives across every active board rather than one, each
   * entry must carry its own coordinates — with one board per unit, taking
   * only the default board would mean a hand-blocked card never reaches the
   * inbox at all.
   */
  board?: string;
  card?: string;
}

/**
 * A pending human item, executor-agnostic. Its shape is copied straight from
 * ACP's permission-request protocol.
 *
 * The truth is a Backlog Card comment in the Storage Work Unit, read through
 * Brain's own pending-items endpoint; a hand and the cockpit read the same
 * data and answer through the same call. Building a second rendering here or
 * routing through `agent_run_*` would create a second implementation.
 *
 * Absent means the source is unreachable; `[]` confirms nothing is waiting on
 * you. Never conflate the two — reporting `[]` as "nothing to decide" would be
 * the worst kind of lie.
 */
export interface PendingItemSource {
  request_id: string;
  /** `permission` (choose an option) or `input` (give text). */
  kind: string;
  /** Who raised it: `acp`, `hand`, or any future executor. Only affects whether
  answering responds back to a live run. */
  source: string;
  question: string;
  /** ACP `PermissionOption`:kind ∈ allow_once|allow_always|reject_once|reject_always */
  options: { optionId: string; name: string; kind: string }[];
  /** An ACP ToolCall summary of what it wants to do, the basis for a person's judgement. */
  tool_call?: { title?: string; kind?: string };
  card: string;
  card_title?: string;
  board: string;
  run_id?: number | string | null;
  asked_at?: string | null;
  assignee?: string | null;
}

export interface WorkCard {
  id: number;
  title: string;
  assignee?: string;
  status?: string;
}

export interface WorkPipeline {
  board?: string | null;
  cursor?: number;
  ready: WorkCard[];
  running: WorkCard[];
  blocked: WorkCard[];
  recent_events: { id: number; card: number; kind: string; created_at: string; need?: string }[];
}

export interface RunSourceRecord {
  board: string;
  card_id: number | string;
  run_id: number | string | null;
  title: string;
  assignee?: string | null;
  status: "running" | "ready" | "blocked" | "unknown";
  holder: "human" | "system" | "external" | "unknown";
  depends_on: Array<number | string>;
  /** Optional until the private P4D source is deployed; projector normalizes missing to []. */
  unlocks?: Array<number | string>;
  last_event: { id: number; kind: string; created_at: string | null } | null;
}

export interface SourceRecord {
  schema_version: 1;
  receipt_id: string;
  type: "answer" | "change" | "run" | "task" | "workitem";
  timestamp: string;
  actor: string;
  target_refs: string[];
  outcome: "answered" | "degraded" | "applied" | "staged" | "completed" | "accepted" | "failed" | "canceled" | "rejected";
  evidence_refs: string[];
  memory_ref?: string;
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
  category: "machine" | "hand" | "mechanism" | "hardware" | "account";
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
  board?: string;
  title?: string;
  category?: string;
  substrate?: "t0" | "t1" | "t2";
  remote: boolean;
  exposure: "private" | "public";
  /** The project declaration's description — the declaration layer's sole
  routing surface. */
  description?: string;
  /** The owning function, sharing its domain with team's labels. */
  division?: string;
  /**
   * Which area this project belongs to, single-valued. Ownership is unique,
   * so actual share is exact rather than the old give-up approximation of
   * splitting weight evenly across attached goals.
   */
  area?: string;
  /**
   * Instances this project is currently using (cron/workflow/hand). Absent
   * when the snapshot has not produced it, so a project card falls back to
   * showing only board counts rather than fabricating data.
   */
  instances?: {
    kind: string; name: string; state: string; detail?: string;
    /** Last activity time, one input to the checkup's idle-days calculation.
    `null` when unavailable. */
    last_active_at?: string | null;
  }[];
  /** Which goals this project serves, many-to-many, merged in from the
  declaration layer's derived view. */
  goals?: string[];
}

/**
 * One area declaration: a never-ending area of responsibility, carrying a
 * quota and a health standard, never `done`. Goals (deadline-bearing,
 * completable) are a different altitude.
 *
 * `why` and `standard` are the area's own definitional fields, explicitly
 * allowed through the private-side allowlist. A missing field means the
 * source contract failed, not a displayable Area.
 */
export interface AreaRecord {
  slug: string;
  title: string;
  why: string;
  standard: string;
  /** The attention quota %, active areas summing to ~100. Read-only display;
  no tool may write it. */
  budget: number;
  status: "active" | "paused" | "archived";
  /**
   * The first-class object nouns of this domain, e.g. `Signal`, `Idea`,
   * `Opportunity`. They are vocabulary, not judgement, so they leave the
   * private side — and must, since without these names visible the frontend
   * degrades into a system monitoring panel.
   */
  objects?: string[];
}

/**
 * One goal declaration.
 *
 * `why` and `success` are the goal's own definitional fields, explicitly
 * allowed through the allowlist. A missing field means the source contract
 * failed, not a displayable Goal. It carries no `budget` either — the quota
 * moved to AreaRecord.
 */
export interface GoalRecord {
  slug: string;
  title: string;
  why: string;
  /** Which area it belongs to, single-valued and required. */
  area?: string;
  /** YYYY-Qn or YYYY-MM-DD. Expiry is a forced review point. */
  horizon?: string;
  success: string[];
  /** Areas have `paused`, goals do not — a goal is only running, done, or
  abandoned. */
  status: "active" | "done" | "dropped";
}

export interface IndexEntry {
  name?: string;
  slug?: string;
  bytes?: number;
  remote?: boolean;
  [k: string]: unknown;
}
