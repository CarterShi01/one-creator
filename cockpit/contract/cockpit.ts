import type { RunProjection } from "./run.js";
import type { RecordProjection } from "./receipt.js";
import type { WorkItemProjection } from "./work-item.js";
import type { BoardProjection, CardGraph, CronJobProjection } from "./board.js";
import type { IndexEntry } from "./snapshot.js";

/**
 * The read-model contract, the spine.
 *
 * This is the shared interface across worktrees: the infra domain fills it from
 * infra's own read surface, intents and project memory fill it from the
 * team/memory line. Fields must not be changed unilaterally in this repo — align
 * on the private side first.
 *
 * The frontend only consumes the CockpitSnapshot returned by GET /api/cockpit and
 * writes no truth source directly.
 */

export interface CockpitSnapshot {
  generated_at: string; // ISO timestamp: when it was fetched
  refreshed_by: "dumper" | "manual"; // who refreshed it
  sources: Record<string, { ok: boolean; detail?: string }>; // per-source liveness; a failed source is marked ok:false only
  focus: FocusFrame;
  messages: MessageItem[]; // the attention deck, pre-sorted by severity descending on the backend
  /** null means the runs source is unreachable; [] confirms there are none. A
  read-only projection; state authority stays with Hermes. */
  runs: RunProjection[] | null;
  /** null means the WorkItem store is unreachable; [] confirms there are none. */
  workitems: WorkItemProjection[] | null;
  /** null means unreachable; [] confirms an empty index. Bodies never appear here. */
  records: RecordProjection[] | null;
  /**
   * The Card execution subgraph. null means the source is unreachable; []
   * confirms there are none. The board is a Card-layer concern, kept parallel to
   * `workitems` (the business layer) rather than merged into it.
   */
  board_graphs: CardGraph[] | null;
  /**
   * The six-column board. null means unreachable; [] confirms there are none.
   * Column order matches upstream Hermes and is not redefined in the frontend.
   */
  boards_detail: BoardProjection[] | null;
  /**
   * The notebook index. null means unreachable; [] confirms there are none.
   *
   * Index only, never bodies — the snapshot is metadata-only without exception.
   * A body is fetched through GET /api/notebook/read only when a person opens
   * one entry. Never inline bodies here for speed's sake; that would broadcast
   * every note on every snapshot refresh.
   */
  notebook: IndexEntry[] | null;
  /**
   * Scheduled jobs, read-only. null means unreachable; [] confirms there are
   * none. Answers what the system does unattended; bodies never appear here.
   */
  cron: CronJobProjection[] | null;
  /**
   * The upper layer of the goals channel: the denominator of attention. An area
   * never ends and carries a quota; misallocation is computed on it. A failed
   * Area source yields []; the channel shows unavailable rather than falling
   * back to a single-layer Goal view.
   */
  areas: AreaCard[];
  /**
   * The lower layer of the goals channel: where an area lands this season. A
   * goal has a horizon and acceptance criteria and can complete; it carries no
   * quota. A failed Goal source yields []; no compatibility object is fabricated.
   */
  goals: GoalCard[];
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
  /** Structural problems in the infra declaration layer, kept separate from
  runtime red (that means restart, this means edit YAML). */
  infraFindings: string[];
  intents: IntentStatus[];
}

export interface FocusFrame {
  mainline: string;
  weekly: string[];
  notdoing: string[];
}

/**
 * One area. Channel position: messages → goals (area → goal, two layers) →
 * projects → team → infrastructure.
 *
 * A four-layer attention model: areas (perpetual, quota-bearing), goals
 * (seasonal, deadline-bearing), projects (weekly, cost/output-bearing), messages
 * (real-time, severity-bearing).
 *
 * An area never becomes `done` — it is healthy or unhealthy, never "finished".
 * That is the line separating it from a GoalCard.
 */
export interface AreaCard {
  slug: string;
  title: string;
  /** Why the area exists long-term. Required. */
  why: string;
  /** The criterion for what counts as a healthy maintenance state. */
  standard: string;
  /**
   * The attention quota %. Read-only display; the frontend must carry no edit
   * control. Misallocation, |actual share − budget|, is what the learner is
   * measured against, and if it could change budget it could make misallocation
   * disappear by adjusting the denominator. A metric must not be changeable by
   * the party being measured.
   */
  budget: number;
  /**
   * Actual share %. null means uncomputable, never 0 — the same discipline as
   * ProjectCard's counts. It is exact now, not an approximation: a project's
   * area is single-valued, removing the old give-up approximation that split
   * weight evenly across N attached goals.
   */
  actual_share: number | null;
  /** |actual_share − budget|. null when actual_share is null. */
  mismatch: number | null;
  /** The misallocation tier. null means unknowable. Thresholds come from the
  private side. */
  level: null | "ok" | "warn" | "high";
  /**
   * The share's basis: cost+cards (the full design) or cards-only (a card-
   * activity estimate). The frontend must label cards-only explicitly, or a
   * reader takes an estimate for a measurement — the repo has no per-project
   * token source today.
   */
  basis?: "cost+cards" | "cards-only" | null;
  status: "active" | "paused" | "archived";
  /**
   * The first-class object nouns of this domain, e.g. `Signal`, `Idea`,
   * `Opportunity`. They answer "what are the things called in this domain" and
   * must be visible in the UI, or the cockpit degrades into a monitoring panel.
   * Listed here does not mean implemented — `objects_backed` answers whether
   * code actually backs it.
   */
  objects: string[];
  /**
   * How many of those first-class objects have a real implementation (at least
   * one live project under this area). `false` means it exists only as a name
   * in the declaration, backed by nothing — that is itself a gap card.
   */
  objects_backed: boolean;
  /** Goal slugs under this area. Empty means no landing point this season, also
  a gap. */
  goals: string[];
  /** Project slugs belonging to this area. */
  projects: string[];
  /** Present means it needs you and drives the channel badge; absent means no
  display. Same as ProjectCard.attention. */
  attention?: { severity: Severity; note: string };
}

/**
 * One goal: where an area lands this season.
 *
 * The line separating it from AreaCard: a goal has an end (horizon plus
 * acceptance), an area does not. It carries no budget — the quota lives on the
 * area.
 */
export interface GoalCard {
  slug: string;
  title: string;
  /** Why this phase is worth doing. */
  why: string;
  /** Which area it belongs to (single-valued). May be missing on an unupgraded
  snapshot, and the UI groups it as unattributed. */
  area?: string;
  horizon?: string;
  /** Verifiable success criteria. */
  success: string[];
  /** Whether the horizon has passed, computed from the declaration and today's
  date, independent of the snapshot. */
  horizon_expired: boolean;
  /** Areas have `paused`, goals do not — a goal is only running, done, or
  abandoned. */
  status: "active" | "done" | "dropped";
  /** Project slugs under this goal. Empty means a goal that exists only in
  words, a gap card. */
  projects: string[];
  /** Present means it needs you and drives the channel badge; absent means no
  display. Same as ProjectCard.attention. */
  attention?: { severity: Severity; note: string };
}

export type Severity = "critical" | "high" | "info" | "ok";
export type MessageGroup = "decision" | "digest" | "workflow" | "infra" | "cost";

export interface Ref {
  label: string;
  href: string;
}

export interface MessageItem {
  id: string;
  severity: Severity; // sort order plus the colour bar
  group: MessageGroup; // a secondary filter lens, not the primary split
  summary: string; // field 1: why this needs looking at now
  evidence_ref: Ref; // field 2: where the evidence is
  action_ref?: Ref; // field 3: where the action is
  guide?: string; // field 4: what to do once there, and what it writes back
  origin?: { kind: "project" | "team" | "infra"; slug: string; label: string }; // where it points back to
  /**
   * Populated, but only for pending human-in-the-loop items — the only source
   * that carries an explicit closed set of actions (ACP options or free text).
   * Every other message still carries only `action_ref` (go look somewhere).
   *
   * Semantics live in `payload.option_id`; `kind` is for UI styling only. Never
   * branch on `kind` semantically — a new ACP option kind would silently
   * misclassify.
   */
  actions?: MessageAction[];
}

/**
 * One action on a message. POST `endpoint` with `payload` as the body, plus
 * `text` when `needsText`.
 *
 * The only production use today is pending human items: POST /api/board/action
 * with `payload.action="board.respond"` to Hermes's work_respond. Do not open a
 * second endpoint for this — the cockpit's board write actions have exactly one
 * entry point.
 */
export interface MessageAction {
  label: string;
  /** UI styling only (primary/secondary/danger). Semantics live in the payload,
  not here. */
  kind: "approve" | "unblock" | "reject" | "open";
  primary?: boolean;
  endpoint: string;
  payload?: Record<string, unknown>;
  /** When true, the UI must collect text from the user first and include it as
  `text` in the payload. */
  needsText?: boolean;
}

export interface ProjectGroup {
  key: string;
  label: string;
  projects: ProjectCard[];
}

export interface ProjectCard {
  slug: string;
  title: string;
  category: string; // the closed set from project's labels: os / venture / knowledge / growth / ops / lab
  /**
   * Which area this project belongs to (single-valued). Different from
   * `category`: category answers "what type of project is this", area answers
   * "whose attention quota does it draw from". They overlap heavily; the UI
   * groups by area primarily.
   */
  area?: string;
  substrate: "t0" | "t1" | "t2";
  /**
   * The project declaration's sole routing surface: what kind of work gets
   * dispatched here. This is the most important text on a project card — without
   * it a card is only a title, answering neither "what capability is in use here"
   * nor "who should this be dispatched to".
   */
  description?: string;
  division?: string; // the owning function, its domain shared with team's labels
  exposure?: "private" | "public"; // a one-way door
  board?: string;
  attention?: { severity: Severity; note: string }; // present means it needs you and drives the domain badge; absent means no display
  /**
   * Instance counts, for the project drill-down only — never in navigation
   * badges, which answer only "how many need you".
   *
   * null means unknown, 0 means genuinely none, and the frontend must
   * distinguish them: null displays as "—". The board used to be a whole-board
   * snapshot, so only the one project matching it got real numbers while every
   * other project was written as 0 — and encoding "unknown" as 0 makes a
   * downstream learner see "this goal has 0% share" and recommend cutting it,
   * when the truth was only that the board was unwired. This is not fastidiousness,
   * it prescribes the wrong remedy.
   */
  running: number | null;
  blocked: number | null;
  ready: number | null;
  /**
   * Instances belong to the project. A running cron job, an active hand, a
   * workflow are all "a project drawing on a capability", so they land here, not
   * in infrastructure, which only answers "do I have the cron capability at all".
   */
  instances?: ProjectInstance[];
  /** Which goals this project serves, many-to-many and optional. Empty means a
  maintenance project attached only to an area. */
  goals?: string[];
  memory_ref?: Ref; // project memory, the team/memory line
  /** The memory/document index under the project's brain-side home.
  metadata-only, no bodies. */
  memory_refs?: Ref[];
  /** The resource index related to this project. metadata-only, no bodies. */
  resource_refs?: Ref[];
}

export interface ProjectInstance {
  kind: "cron" | "workflow" | "hand" | "card";
  name: string;
  state: "running" | "blocked" | "ready" | "dead";
  detail?: string;
}

export interface TeamSummary {
  roles: number;
  divisions: { key: string; label: string; count: number }[];
  /**
   * The resource portal's landing surface in the cockpit.
   *
   * The mental model is fixed in the design: team is a resource manager, where
   * resources are first-class and roles are consumers. So this gives both the
   * roster (who exists) and resources (what capability exists), plus their
   * reuse relationship. A failed source yields `undefined`, and the team
   * channel shows unavailable rather than falling back to role counts.
   */
  portal?: TeamPortal;
}

export interface TeamPortal {
	  stats: {
	    roles: number;
	    resources: number;
	    by_kind: { kind: string; count: number }[];
	    marketplaces: number;
	    pending_drafts?: number;
	  };
	  roster: TeamRole[];
	  resources: TeamResource[];
	  drafts?: TeamResourceDraft[];
	  /** Governance items already normalized into "needs your attention" — the
	  team channel's only source of exceptions. */
	  health: TeamHealthItem[];
	}

export interface TeamResourceDraft {
  draft_id: string;
  kind: string;
  status: string;
  source?: string;
  created_at?: string | null;
  created_by?: string | null;
  project?: string | null;
  role?: string | null;
  title: string;
  reason: string;
  effect?: string;
  name?: string | null;
  target_scope?: string | null;
  targets: { layer?: string; path?: string; object_ref?: string }[];
  legacy?: Record<string, unknown>;
}

export interface TeamRole {
  name: string;
  division: string;
  hand: string;
  project?: string;
  is_orchestrator: boolean;
  does: string;
  /** Already-resolved resources, grouped by kind; the frontend only renders. */
  resources: { kind: string; names: string[] }[];
  resource_count: number;
}

export interface TeamResource {
  name: string;
  kind: string; // skill | mcp | cc-plugin | command | hook
  does?: string;
  source?: string; // marketplace / source declaration
  division?: string;
  /** Reverse dependencies: which roles resolve to it (a reuse count). */
  consumers: string[];
  /** The part inherited from group bindings via nearest-wins, a v2-selector-only signal. */
  inherited: string[];
  orphan: boolean; // zero consumers
}

export interface TeamHealthItem {
  kind: "orphan" | "thin_role" | "no_desc" | "dup_desc";
  name: string;
  detail: string;
  severity: Severity;
}

export type InfraCategory = "机器" | "硬件" | "手" | "机制" | "账号";

export interface InfraGroup {
  category: InfraCategory;
  items: InfraCapability[];
}

export interface InfraCapability {
  name: string;
  ref: string;
  title?: string;
  description?: string;
  domain?: string; // mechanism only: scheduling, knowledge storage, ingress IO, routed calls
  // spec (static)
  layer: string;
  platform?: string;
  engine?: string;
  machine_ref?: string;
  status?: "active" | "planned" | "offline" | "retired";
  modes?: ("interactive" | "headless" | "service")[];
  declared_in?: string;
  recover_how?: string;
  // metrics (current)
  presence: boolean;
  health: "ok" | "red" | "skip";
  critical: boolean;
  freshness?: string;
  // derived relations
  /** Per-assertion detail. An empty array means nothing watches it at all — the
  criterion for the `unverified` gap. */
  expectations: InfraExpectation[];
  /** Which capabilities this red disables; the exception band sorts by it,
  fixing the widest-impact first. */
  impacted_capabilities: string[];
}

export interface InfraExpectation {
  name: string;
  severity: "critical" | "warn";
  state: "ok" | "red" | "skip";
  detail: string;
  source: "declared" | "derived";
}

export interface IntentStatus {
  id: string;
  /** Kept in sync with `intent.ts`'s INTENT_TARGETS. */
  target: "team" | "memory" | "project" | "goal" | "area";
  label: string;
  state: "submitted" | "applied";
}
