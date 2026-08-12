import type { BoardColumn } from "../types";
import type { BoardLike } from "../board-scope";
import { BOARD_COLUMNS, type BoardCardBrief } from "../../../contract/board";
import { EmptyState } from "./States";
import { LayoutGrid } from "lucide-react";

/**
 * The six-column board, card layer, ported from an earlier internal
 * board's shape with data now flowing through MCP.
 *
 * Column order matches the upstream board-columns constant exactly and is
 * never redefined on the frontend — one missing column or a reordering
 * would break a person's mental model of "where this card is" against the
 * upstream system.
 *
 * Two truthful-presentation disciplines: per-column truncation must be
 * shown, since the easiest way for a board to lie is showing only the
 * first N cards while implying the whole set; and an empty column still
 * occupies its slot, since an empty column is itself information ("no
 * cards blocked" is good news) — hiding it would make the board's shape
 * jump around with the data, and a person could no longer scan it by
 * spatial memory.
 *
 * The input type is widened to accept either a project board or a single
 * WorkItem's execution subgraph board, letting both share this one
 * component. An earlier note said the only difference between the two was
 * that graph nodes carried no priority field — card-level priority has
 * since been removed entirely, so now even that difference is gone.
 */

const COLUMN_LABEL: Record<BoardColumn, string> = {
  triage: "待分诊",
  todo: "待办",
  ready: "就绪",
  running: "进行中",
  blocked: "阻塞",
  done: "完成",
};

/** Colored only when off the normal state — coloring everything is the
 same as coloring nothing. */
const COLUMN_TONE: Partial<Record<BoardColumn, string>> = {
  running: "oc-board-col-running",
  blocked: "oc-board-col-blocked",
};

function BoardCard({
  card,
  onOpen,
}: {
  card: BoardCardBrief;
  onOpen?: (card: BoardCardBrief) => void;
}) {
  const interactive = Boolean(onOpen);
  return (
    <li>
      <button
        type="button"
        className={`oc-board-card oc-board-card-${card.status}`}
        disabled={!interactive}
        onClick={() => onOpen?.(card)}
        title={card.title}
      >
        <span className="oc-board-card-title">{card.title}</span>
        <span className="oc-board-card-meta">
          <span className="mono">#{card.id}</span>
          {card.assignee && <span>@{card.assignee}</span>}
          {/* the presence of run_id means this card has an active run — the
              write action's guard parameter comes from here */}
          {card.run_id != null && <span className="mono">run {card.run_id}</span>}
        </span>
      </button>
    </li>
  );
}

export function BoardView({
  board,
  onOpenCard,
}: {
  board: BoardLike;
  onOpenCard?: (card: BoardCardBrief) => void;
}) {
  const total = BOARD_COLUMNS.reduce((sum, col) => sum + (board.columns[col]?.length ?? 0), 0);
  const anyTruncated = BOARD_COLUMNS.some((col) => board.truncated?.[col] === true);
  /*
   * "Authoritatively confirmed empty" is a strong claim, only warranted
   * when genuinely nothing is being hidden. When truncated, a board
   * showing zero cards across all six columns means precisely that the
   * unseen part is everything — exactly when the columns and the
   * truncation banner must still render normally, rather than being
   * papered over with a false "confirmed empty."
   */
  if (total === 0 && !anyTruncated) {
    return (
      <EmptyState
        icon={LayoutGrid}
        title={`${board.label} 上没有卡`}
        hint="这是权威确认的空板，不是源故障 —— 源不可达时这里根本不会渲染。"
      />
    );
  }
  return (
    // the accessible name uses the label (a work item's title or a
    // project board's name), never the board's slug — with N boards on
    // one page, sharing one generic name would give N identically-named,
    // effectively nameless landmarks
    <section className="oc-board" aria-label={`看板 ${board.label}`}>
      {BOARD_COLUMNS.map((col) => {
        const cards = board.columns[col] ?? [];
        const truncated = board.truncated?.[col] === true;
        return (
          <div key={col} className={`oc-board-col ${COLUMN_TONE[col] ?? ""}`.trim()}>
            <header className="oc-board-col-head">
              <span className="oc-board-col-name">{COLUMN_LABEL[col]}</span>
              <span className="oc-board-col-count mono">
                {cards.length}
                {truncated ? "+" : ""}
              </span>
            </header>
            {cards.length === 0 ? (
              <p className="oc-board-col-empty">—</p>
            ) : (
              <ul className="oc-board-col-list">
                {cards.map((card) => (
                  <BoardCard key={card.id} card={card} onOpen={onOpenCard} />
                ))}
              </ul>
            )}
            {truncated && (
              <p className="oc-board-col-truncated" role="status">
                还有更多未显示 —— 请刷新或让手经 Brain 查询完整列表
              </p>
            )}
          </div>
        );
      })}
    </section>
  );
}
