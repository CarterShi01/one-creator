import { BOARD_COLUMNS, type BoardColumn, type BoardProjection } from "../../../contract/board.js";
import type { DecisionItem, PendingItemSource } from "../../../contract/authority-read.js";

type Row = Record<string, unknown>;

function object(value: unknown): Row {
  return value != null && typeof value === "object" && !Array.isArray(value) ? value as Row : {};
}

function rows(value: unknown, key: string): Row[] {
  const found = object(value)[key];
  return Array.isArray(found) ? found.filter((item): item is Row => item != null && typeof item === "object" && !Array.isArray(item)) : [];
}

export interface BoardSourceProjection {
  summary: Record<string, { running: string[]; blocked: string[]; ready: string[]; oldest_blocked_at: null; last_move_at: string | null }>;
  details: BoardProjection[];
  pending: PendingItemSource[];
  decisions: DecisionItem[];
}

export function projectBoard(board: string, cardsResponse: unknown, changesResponse: unknown, pendingResponse: unknown): BoardSourceProjection {
  const columns = Object.fromEntries(BOARD_COLUMNS.map((name) => [name, []])) as unknown as Record<BoardColumn, BoardProjection["columns"][BoardColumn]>;
  for (const card of rows(cardsResponse, "cards")) {
    const status = String(card.status ?? "unknown");
    if (!(BOARD_COLUMNS as readonly string[]).includes(status)) continue;
    columns[status as BoardColumn].push({
      id: String(card.id ?? ""),
      title: String(card.title ?? ""),
      assignee: typeof card.assignee === "string" ? card.assignee : null,
      status: status as BoardColumn,
      run_id: typeof card.run_id === "string" || typeof card.run_id === "number" ? card.run_id : null,
      lease: null,
    });
  }
  const events = rows(changesResponse, "events").map((event) => ({
    id: Number(event.id ?? 0),
    card: String(event.card ?? ""),
    kind: String(event.kind ?? "unknown"),
    created_at: typeof event.created_at === "string" ? event.created_at : null,
  }));
  const pending = rows(pendingResponse, "pending") as unknown as PendingItemSource[];
  const sourceTruncated = object(cardsResponse).truncated;
  const truncated = Object.fromEntries(BOARD_COLUMNS.map((name) => [
    name,
    typeof sourceTruncated === "object" && sourceTruncated != null && !Array.isArray(sourceTruncated)
      ? (sourceTruncated as Row)[name] === true
      : sourceTruncated === true,
  ])) as Record<BoardColumn, boolean>;
  const detail: BoardProjection = {
    board,
    cursor: events.at(-1)?.id ?? 0,
    columns,
    truncated,
    recent_events: events,
  };
  const decisions: DecisionItem[] = pending.map((row) => ({
    id: String(row.request_id || `${row.board}:${row.card}`),
    kind: "blocked",
    severity: "high",
    summary: row.question || row.card_title || "blocked",
    board: row.board,
    card: row.card,
    evidence_ref: `kanban://${row.board}/${row.card}`,
    guide: "Respond to the pending request.",
  }));
  return {
    summary: {
      [board]: {
        running: columns.running.map((row) => row.id),
        blocked: columns.blocked.map((row) => row.id),
        ready: columns.ready.map((row) => row.id),
        oldest_blocked_at: null,
        last_move_at: events.at(-1)?.created_at ?? null,
      },
    },
    details: [detail],
    pending,
    decisions,
  };
}
