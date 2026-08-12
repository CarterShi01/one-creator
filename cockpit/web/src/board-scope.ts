import {
  BOARD_COLUMNS,
  type BoardCardBrief,
  type BoardColumn,
  type BoardColumnCard,
  type BoardProjection,
  type CardGraph,
} from "../../contract/board";
import type { WorkItemProjection } from "../../contract/work-item";

/**
 * The WorkItem ↔ board scoping layer, pure functions, no React.
 *
 * A WorkItem corresponds to one Storage Work Unit and one Backlog project; all
 * three share `(project, unit)`, so a board is naturally the exact execution
 * boundary of this piece of work.
 *
 * This is a revision of an earlier design, not its implementation. The
 * original split the two entry points as: the runs page shows the
 * (project-level) board, while the WorkItem detail page drills into its own
 * subgraph via `root_card_ref`, explicitly not rolling the DAG up to the
 * WorkItem layer. This module now slices the runs page's board by WorkItem
 * too, the opposite of that split — a deliberate founder decision, not an
 * incidental change. Do not cite the earlier design to argue against this; it
 * argues the other way.
 *
 * Where the card set comes from, and its two hard boundaries: a CardGraph is
 * the root card plus every ancestor it depends on, and a WorkItem's child
 * cards are exactly the root's dependencies, so the subgraph's card set
 * approximates the WorkItem's. Keep two boundaries in mind: direction — a
 * card downstream of root, or a side branch that is not an ancestor, is not in
 * the graph and will not appear on this board; and two readers with two
 * different limits, so the summary count and the board's card count can
 * legitimately disagree — that is not a bug to chase down.
 *
 * Three honesty disciplines that cannot be dropped: "no graph" has four
 * distinct reasons and they must be presented separately, rendering them all
 * as an empty board is a lie; a truncated graph means all six columns are
 * marked truncated, since truncation is a whole-graph fact and any column
 * could be missing cards; and cards whose status has no column
 * (archived/unknown) must not be silently dropped — they never enter the six
 * columns, but they must be accounted for.
 */

const ROOT_RE = /^kanban:\/\/([^/]+\/[^/]+)\/([^/]+)$/;

/**
 * The minimal shape `BoardView` actually needs. `BoardProjection` satisfies it
 * structurally (with a `label` added), so a project board and a subgraph board
 * can share the same component.
 *
 * Cards use `BoardCardBrief`, already the common parent type of a board's
 * column card and a graph's node.
 *
 * The judgement recorded here still holds even though card-level priority has
 * since retired entirely: when two egress allowlists genuinely differ in
 * shape, let the type say so — don't paper over the difference with an
 * optional field. Apply the same rule to any future field like this.
 */
export interface BoardLike {
  /** This board's display name. Must be unique — N boards sharing an accessible
  name is the same as having none. */
  label: string;
  columns: Record<BoardColumn, BoardCardBrief[]>;
  truncated: Record<BoardColumn, boolean>;
}

/** `board/root_id` → graph. `null` means the graph source is unreachable,
 never "no graph". */
export type GraphIndex = Map<string, CardGraph> | null;

/** Build an index; a linear `find` per item is O(items × graphs), wasted work
 on the render path. */
export function indexGraphs(graphs: CardGraph[] | null | undefined): GraphIndex {
  if (graphs == null) return null;
  return new Map(graphs.map((graph) => [`${graph.board}/${graph.root_id}`, graph]));
}

/**
 * Locate a WorkItem's execution subgraph.
 *
 * Four failure states, kept deliberately separate — they mean completely
 * different things to a person, and used to all render as "nothing shown".
 * `no-root` especially needs its own case: a partner's `root_card` is trimmed
 * server-side, and conflating it with "binding not yet complete" would make
 * the system look broken.
 */
export type WorkItemGraph =
  | { kind: "ok"; graph: CardGraph }
  /** `root_card` is null: root binding is not yet complete, or a partner's join
  key was trimmed server-side. */
  | { kind: "no-root" }
  /** The graph source is unreachable this time. Never "no graph". */
  | { kind: "source-down" }
  /** The source answered but this root is not in the index. There is more than
  one possible reason; do not assert which one in the copy. */
  | { kind: "no-graph" };

export function rootPartsOf(item: WorkItemProjection): { board: string; rootId: string } | null {
  const match = ROOT_RE.exec(item.root_card?.href ?? "");
  return match ? { board: match[1], rootId: match[2] } : null;
}

/**
 * Is this work's board exclusively its own?
 *
 * A newly created piece of work now gets one board per WorkItem, and when
 * that holds, the cards on the board are exactly its cards — the six columns
 * are the exact answer, no subgraph approximation needed and none of the
 * honesty caveats that come with it. The criterion is `board = <project>/
 * <unit>` with the unit prefixed by the WorkItem id, a stable identity
 * mechanically derived from the creation contract; older project boards or
 * single-segment board names do not qualify.
 */
export function ownsBoard(item: WorkItemProjection): boolean {
  if (item.board == null) return false;
  const [project, unit, ...rest] = item.board.split("/");
  return rest.length === 0
    && item.project.href === `project://${project}`
    && unit.startsWith(`${item.id}-`);
}

/** This work's exact board, only when it exclusively owns one. */
export function exactBoardOf(
  item: WorkItemProjection,
  boards: BoardProjection[] | null | undefined,
): BoardProjection | null {
  if (!ownsBoard(item) || boards == null) return null;
  return boards.find((board) => board.board === item.board) ?? null;
}

export function lookupWorkItemGraph(item: WorkItemProjection, index: GraphIndex): WorkItemGraph {
  const root = rootPartsOf(item);
  if (!root) return { kind: "no-root" };
  if (index == null) return { kind: "source-down" };
  const graph = index.get(`${root.board}/${root.rootId}`);
  return graph ? { kind: "ok", graph } : { kind: "no-graph" };
}

/** A narrow interface: just the graph, for callers that don't need to
 distinguish failure reasons. */
export function graphFor(
  item: WorkItemProjection,
  graphs: CardGraph[] | null | undefined,
): CardGraph | null {
  const found = lookupWorkItemGraph(item, indexGraphs(graphs));
  return found.kind === "ok" ? found.graph : null;
}

function emptyColumns(): Record<BoardColumn, BoardCardBrief[]> {
  return Object.fromEntries(
    BOARD_COLUMNS.map((col) => [col, [] as BoardCardBrief[]]),
  ) as Record<BoardColumn, BoardCardBrief[]>;
}

const COLUMN_SET = new Set<string>(BOARD_COLUMNS);

export interface ScopedBoard {
  board: BoardLike;
  /** `archived`/`unknown` deliberately have no column by contract, but must not
  disappear because of it. */
  offColumn: BoardCardBrief[];
}

/**
 * Project one execution subgraph into a six-column board.
 *
 * Column order always follows the upstream constant, and an empty column
 * still holds its place — the board's shape does not shift with the data, so
 * a person can scan it from position memory, matching BoardView's own
 * discipline.
 */
export function boardFromGraph(graph: CardGraph, label: string): ScopedBoard {
  const columns = emptyColumns();
  const offColumn: BoardCardBrief[] = [];
  for (const card of graph.cards) {
    if (COLUMN_SET.has(card.status)) columns[card.status as BoardColumn].push(card);
    else offColumn.push(card);
  }
  // truncation marks all six columns: it is a whole-graph fact, and the
  //   missing cards could belong to any column; marking only one would make
  //   the other five look complete.
  const truncated = Object.fromEntries(
    BOARD_COLUMNS.map((col) => [col, graph.truncated]),
  ) as Record<BoardColumn, boolean>;
  return { board: { label, columns, truncated }, offColumn };
}

/** Convert a project board into `BoardLike`, for the fallback rendering path. */
export function boardFromProjection(board: BoardProjection): BoardLike {
  return { label: board.board, columns: board.columns, truncated: board.truncated };
}

export interface UnassignedReport {
  entries: { board: string; cards: BoardColumnCard[] }[];
  /**
   * A truncated graph makes the attribution judgement itself unreliable: a
   * truncated-away card really does belong to a WorkItem but still lands in
   * this list. The copy must soften to "attribution unknown", never assert
   * "belongs to no work item".
   */
  uncertain: boolean;
}

/**
 * Cards on a project board belonging to no WorkItem.
 *
 * Once boards are sliced by WorkItem, these cards vanish from view entirely —
 * and they genuinely exist. Silently dropping them would violate this repo's
 * discipline that unknown must never pose as empty, so they get their own
 * accounted-for section.
 *
 * Attribution is computed only against WorkItem graphs, never the full graph
 * set: the graph roots returned are the board's sink cards, and a sink is not
 * a WorkItem's root. A card in a non-WorkItem graph mistakenly counted as
 * attributed would appear nowhere at all — no WorkItem points at that graph so
 * nothing renders it, and it is excluded here as already attributed. That is
 * exactly the "showing something as nothing" this function exists to prevent.
 */
export function unassignedCards(
  boards: BoardProjection[] | null | undefined,
  index: GraphIndex,
  workitems: WorkItemProjection[] | null | undefined,
): UnassignedReport {
  const empty: UnassignedReport = { entries: [], uncertain: false };
  if (boards == null || boards.length === 0) return empty;
  // never make this judgement when the graph source is unreachable — that would
  // report "attribution unknown" as "no attribution"
  if (index == null || workitems == null) return empty;
  const covered = new Set<string>();
  // an exclusive board is wholly attributed by name, needing no per-card
  // computation and unaffected by subgraph truncation
  const ownedBoards = new Set(
    workitems.filter(ownsBoard).map((item) => item.board as string),
  );
  let uncertain = false;
  for (const item of workitems) {
    if (ownsBoard(item)) continue;   // an exclusive board is already wholly attributed; no subgraph approximation needed
    const found = lookupWorkItemGraph(item, index);
    if (found.kind !== "ok") continue;
    if (found.graph.truncated) uncertain = true;
    for (const card of found.graph.cards) covered.add(`${found.graph.board}/${card.id}`);
  }
  const entries: { board: string; cards: BoardColumnCard[] }[] = [];
  for (const board of boards) {
    if (ownedBoards.has(board.board)) continue;
    const cards = BOARD_COLUMNS
      .flatMap((col) => board.columns[col] ?? [])
      .filter((card) => !covered.has(`${board.board}/${card.id}`));
    if (cards.length) entries.push({ board: board.board, cards });
  }
  return { entries, uncertain };
}
