import type { AuditStatus } from "./receipt.js";

/**
 * The board contract (the Card layer).
 *
 * Kept parallel to work-item.ts (the coarse-grained business object), never
 * merged: the board is Card-layer execution detail, and the DAG is deliberately
 * not rolled up into the WorkItem layer — merging would contaminate both read
 * models.
 *
 * Card/DAG truth lives in the Storage Work Unit's Backlog markdown; claim/run
 * ordering lives in Brain's database. Bodies (body/comments/result/worker
 * context) are not in this contract — they go through on-demand endpoints,
 * since the snapshot is metadata-only without exception.
 */

/**
 * The contract's closed set of statuses: the six production states plus
 * `archived` and `unknown`.
 *
 * The board is rendered natively in the cockpit, so its columns must match
 * Hermes's own six. Merging triage and todo would stack "not yet triaged" and
 * "ready" in the same column, and a person could not tell which cards were never
 * looked at. Merging is only used to normalize legacy values that genuinely
 * still exist.
 *
 * That normalization happens on the Brain projection side, never in the
 * frontend — otherwise every consumer would need its own mapping table that
 * could drift unnoticed. An unrecognized value is always `unknown`, never
 * folded into `ready`: showing a done card as todo is far more dangerous than
 * showing it as unknown.
 */
export const BOARD_CARD_STATUS = [
  "triage",
  "todo",
  "ready",
  "running",
  "blocked",
  "done",
  "archived",
  "unknown",
] as const;

export type BoardCardStatus = (typeof BOARD_CARD_STATUS)[number];

/**
 * Board column order matches the backlog adapter's own column order.
 * `archived` and `unknown` deliberately have no column: the former is an exit
 * state, the latter means "we did not recognize this", and giving it a column
 * would normalize a failure.
 */
export const BOARD_COLUMNS = [
  "triage",
  "todo",
  "ready",
  "running",
  "blocked",
  "done",
] as const;

export type BoardColumn = (typeof BOARD_COLUMNS)[number];

/** One card on the board (metadata-only). */
/**
 * The claim lease on a card.
 *
 * This column can only come from OC: Backlog has no lease concept and Hermes
 * has no holder identity. Who currently holds a card and how long until it
 * expires is the first piece of information a person needs to decide whether
 * to step in — before this, the cockpit could not tell whether a running card
 * meant someone was actively working it or a hand had crashed with the lease
 * not yet expired.
 *
 * `expires_in_s` is computed server-side as remaining seconds, not an absolute
 * timestamp: the frontend must not subtract server time from its own clock,
 * since clock skew would produce negative values or a false "plenty of time
 * left".
 *
 * `run_id` is deliberately not repeated here: the card already carries one for
 * the run-id guard, and a second copy in the lease would leave consumers
 * unsure which to trust. The lease's own internal run id is for ordering only,
 * never shown to a person.
 */
export interface CardLease {
  /** `user/hand`: who holds it. */
  holder: string;
  /** Remaining seconds; `null` when unavailable. */
  expires_in_s: number | null;
}

export interface BoardCardBrief {
  id: string;
  title: string;
  assignee: string | null;
  status: BoardCardStatus;
  /**
   * Brain's current run id. A write action must echo it back unchanged for the
   * run-id guard. `null` means this card has no active run, never 0.
   */
  run_id: number | null;
  /** The claim lease; `null` means nobody currently holds it, or the lease
  expired. See `CardLease`. */
  lease: CardLease | null;
}

/**
 * A card on a board column.
 *
 * Card-level `priority` has been retired entirely, since it was written but
 * never read (nothing sorted by it), the cockpit deliberately never rendered
 * it, and the real sorting axis is a level up, from
 * `workItemPriority(labels) = impact*4 + urgency` — the old 0–5 → High/Medium/
 * Low mapping had always been lossy.
 *
 * This interface is identical to `BoardCardBrief` today but is kept separate
 * rather than aliased: "the card on a board column" and "the card as a graph
 * node" are two independent egress allowlists, and looking the same today does
 * not mean they will tomorrow — merging them would force splitting the type
 * back apart the moment either side adds a field.
 */
export type BoardColumnCard = BoardCardBrief;

/**
 * The six-column projection of one board.
 *
 * Kept parallel to the snapshot's `work_pipeline` (a single-board, three-column
 * summary feeding the learner), never merged: that is a summary, this is the
 * board a person operates.
 */
export interface BoardProjection {
  board: string;
  /** The event cursor. */
  cursor: number;
  columns: Record<BoardColumn, BoardColumnCard[]>;
  /**
   * A per-column truncation flag. The frontend must present it explicitly — a
   * board's easiest way to mislead is showing the first N cards while implying
   * completeness, and a person deciding from an incomplete board.
   */
  truncated: Record<BoardColumn, boolean>;
  recent_events: Array<{
    id: number;
    card: string;
    kind: string;
    created_at: string | null;
    need?: string;
  }>;
}

/** A node in the subgraph: a card plus its layer number. */
export interface CardGraphNode extends BoardCardBrief {
  /** The maximum hop count from the root card. Rendering layers directly by it,
  so the frontend needs no layout algorithm. */
  depth: number;
}

/**
 * One Card execution subgraph: the root card plus every ancestor it depends on.
 * An edge `parent → child` means the child depends on the parent, which
 * completes first.
 */
export interface CardGraph {
  board: string;
  root_id: string;
  cards: CardGraphNode[];
  /** Only edges whose both ends appear in `cards` are present; a dangling edge is
  already dropped on the Brain side. */
  links: Array<{ parent: string; child: string }>;
  /**
   * The graph was truncated. The frontend must present it explicitly: appearing
   * complete would let a person decide from an incomplete graph.
   */
  truncated: boolean;
}

/**
 * Card detail, only from an on-demand endpoint, never in the snapshot — it
 * carries a body, and the snapshot is metadata-only without exception.
 */
export interface BoardCardDetail extends BoardCardBrief {
  body: string | null;
  result: string | null;
  parents: Array<{ id: string; result: string | null }>;
  comments: Array<{ author: string; body: string }>;
  attachments: Array<{ filename: string; content_type: string; size: number }>;
}

/**
 * The board write action closed set: seven of them.
 *
 * Deliberately excluded, each a judged safety decision, not a gap: `claim` is
 * an executor's action, and a person claiming would race the Hermes dispatcher
 * for the same run; `sweep` is a housekeeping primitive, not a work surface;
 * editing dependency edges changes the execution plan itself, a completely
 * different risk class.
 *
 * `unblock`/`reassign` are allowed (`priority` has since retired entirely).
 * They were once recorded as "the Brain side genuinely has no matching tool" —
 * a feature gap mistakenly recorded as a safety decision, since the underlying
 * capability always existed. Fixed per the rule that a mere feature limitation
 * gets removed. The source of truth is
 * `brain-mcp/kernel/boundary/persona.py::BOARD_WRITES`.
 *
 * Why it had to be fixed: the decision queue derives blocked cards into a
 * "waiting on your yes" queue, the core of the cockpit's exception-first
 * surface. Without unblock, the cockpit puts something in front of you with no
 * way to act on it, forcing a jump to a tool bound to localhost and
 * unreachable from a public terminal.
 *
 * This table is now a generated artifact. The `satisfies` below still
 * guarantees that a member added to the generated set without its shape being
 * filled in goes red in tsc immediately — generation solves member sync,
 * `satisfies` solves shape completeness.
 */
// the closed set itself is generated from persona.py::BOARD_WRITES; this only
// re-exports it, and hand-writing it was the cause of the drift this fixes
export { BOARD_ACTIONS } from "./board-actions.gen.js";
import { BOARD_ACTIONS } from "./board-actions.gen.js";

export type BoardAction = (typeof BOARD_ACTIONS)[number];

interface BoardActionTarget {
  board: string;
  task_id: string;
}

export type BoardActionRequest =
  | (BoardActionTarget & { action: "board.comment"; body: string })
  | (BoardActionTarget & {
      action: "board.complete";
      result: string;
      summary?: string;
      expected_run_id: number;
    })
  | (BoardActionTarget & {
      action: "board.block";
      reason: string;
      expected_run_id: number;
    })
  | (BoardActionTarget & { action: "board.cancel" })
  // `expected_run_id` is optional for these three actions, matching Brain's own
  // signature — not a relaxed guard. complete/block necessarily act on a running
  // card, which always has a run; a blocked card may never have run at all
  // (a human-gated one, for instance), and requiring it there would make such
  // cards permanently unresolvable. When given it is checked; when omitted, the
  // state guard covers it instead.
  | (BoardActionTarget & {
      action: "board.unblock";
      reason?: string;
      expected_run_id?: number;
    })
  | (BoardActionTarget & {
      action: "board.reassign";
      assignee: string;
      expected_run_id?: number;
    })
  /**
   * Answering a pending human-in-the-loop item. This is the only action in the
   * closed set that does not map to a kanban_* primitive — it maps to
   * work_respond, since dispatching the response (a live run vs. delivery
   * through card context) is Brain's concern, not a board primitive.
   *
   * `option_id` is ACP's optionId; `text` is an input-kind answer. Exactly one
   * is given; neither given means nothing was answered — never a default,
   * never a guess.
   */
  | (BoardActionTarget & {
      action: "board.respond";
      request_id: string;
      option_id?: string;
      text?: string;
    });

/**
 * A build-time invariant: every member of the closed set must have a request
 * shape. A generated or hand-written entry added without a matching union
 * member goes red in tsc here, rather than being discovered after a user
 * clicks and nothing lands.
 */
const _BOARD_ACTION_SHAPES = {
  "board.comment": {} as Extract<BoardActionRequest, { action: "board.comment" }>,
  "board.complete": {} as Extract<BoardActionRequest, { action: "board.complete" }>,
  "board.block": {} as Extract<BoardActionRequest, { action: "board.block" }>,
  "board.cancel": {} as Extract<BoardActionRequest, { action: "board.cancel" }>,
  "board.unblock": {} as Extract<BoardActionRequest, { action: "board.unblock" }>,
  "board.reassign": {} as Extract<BoardActionRequest, { action: "board.reassign" }>,
  "board.respond": {} as Extract<BoardActionRequest, { action: "board.respond" }>,
} satisfies Record<BoardAction, { action: BoardAction }>;
void _BOARD_ACTION_SHAPES;

/**
 * The write action result.
 *
 * `stale: true` is a contract, not an implementation suggestion: no automatic
 * retry, no silent swallowing, no presenting as success — only refreshing the
 * card and telling the person it has moved on. The Hermes dispatcher and a
 * person write this table concurrently, and the run-id guard is the only
 * protection; swallowing this response would disable that protection.
 */
export interface BoardActionResult {
  ok: boolean;
  /** The run-id guard refused: the expected run is no longer the current one. */
  stale?: boolean;
  note?: string | null;
  audit?: AuditStatus;
}

/**
 * Scheduled jobs (cron), a snapshot-layer projection.
 *
 * The truth source is the agent's own cron jobs; the webui reads the same
 * data. It answers what the system does on its own unattended: which jobs are
 * scheduled, when they run next, how the last run went.
 *
 * `prompt`/`script`/`workdir` are deliberately absent: a job's prompt/script is
 * free text that becomes an agent instruction on a schedule with nobody in the
 * loop. The snapshot is resident and reaches every consumer, and a body should
 * not live there permanently. Brain's constructive allowlist emits only
 * presence (has_prompt/has_script); `workdir` is a private-side absolute path
 * and is likewise excluded.
 *
 * Bodies and write actions live in a separate on-demand contract, fetched and
 * sent only when a job is opened — the same discipline as elsewhere: a body
 * appears only on the on-demand path.
 */
export const CRON_STATE = ["idle", "running", "disabled", "error", "unknown"] as const;

export type CronState = (typeof CRON_STATE)[number];

export interface CronJobProjection {
  id: string;
  name: string;
  /** The cron expression: a structured scheduling fact, not a body. */
  schedule: string;
  schedule_display: string | null;
  enabled: boolean;
  /** `enabled=false` overrides everything else: a disabled job showing as idle
  would make a person believe it still runs tonight. */
  state: CronState;
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null;
  /** Already stripped of absolute paths. */
  last_error: string | null;
  profile: string | null;
  model: string | null;
  provider: string | null;
  skills: string[];
  deliver: string | null;
  repeat: boolean | null;
  /** `true` means a pure script that never feeds the brain — a more controlled
  category, worth distinguishing in the UI. */
  no_agent: boolean;
  /** Presence only, never the body. */
  has_prompt: boolean;
  has_script: boolean;
}
