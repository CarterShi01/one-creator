import type { BoardProjection, BoardColumnCard, BoardColumn } from "../types";
import { BOARD_COLUMNS } from "../../../contract/board";
import { EmptyState } from "./States";
import { LayoutGrid } from "lucide-react";

/**
 * 六列看板(Card 层)—— 移植自 hermes-webui 的看板形态，数据换成走 MCP。
 *
 * 列序与 Hermes 上游 `BOARD_COLUMNS` 一致，**不在前端重新定义** ——
 * 少一列或换个顺序，人对"这张卡走到哪了"的心智就和 Hermes 那边对不上了。
 *
 * 两条如实呈现的纪律:
 *   · **逐列截断必须显示** —— 看板最容易骗人的方式就是只显示前 N 张却让人以为是全部;
 *   · **空列照样占位** —— 一列空着是信息("没有卡被阻塞"是好消息)，把它隐藏掉
 *     会让板的形状随数据跳动，人就没法用位置记忆扫板。
 */

const COLUMN_LABEL: Record<BoardColumn, string> = {
  triage: "待分诊",
  todo: "待办",
  ready: "就绪",
  running: "进行中",
  blocked: "阻塞",
  done: "完成",
};

/** 只有非常态才上色 —— 全都上色等于都没上色。 */
const COLUMN_TONE: Partial<Record<BoardColumn, string>> = {
  running: "oc-board-col-running",
  blocked: "oc-board-col-blocked",
};

function BoardCard({
  card,
  onOpen,
}: {
  card: BoardColumnCard;
  onOpen?: (card: BoardColumnCard) => void;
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
          {/* run_id 出现即表示这张卡有活跃 run —— 写动作的守卫参数就来自这里 */}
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
  board: BoardProjection;
  onOpenCard?: (card: BoardColumnCard) => void;
}) {
  const total = BOARD_COLUMNS.reduce((sum, col) => sum + (board.columns[col]?.length ?? 0), 0);
  if (total === 0) {
    return (
      <EmptyState
        icon={LayoutGrid}
        title={`板 ${board.board} 上没有卡`}
        hint="这是权威确认的空板，不是源故障 —— 源不可达时这里根本不会渲染。"
      />
    );
  }
  return (
    <section className="oc-board" aria-label={`看板 ${board.board}`}>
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
                还有更多未显示 —— 完整列表在 Hermes 看板
              </p>
            )}
          </div>
        );
      })}
    </section>
  );
}
