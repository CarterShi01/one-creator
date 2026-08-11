import type { BoardColumn } from "../types";
import type { BoardLike } from "../board-scope";
import { BOARD_COLUMNS, type BoardCardBrief } from "../../../contract/board";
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
 *
 * 入参放宽到 `BoardLike`(见 `board-scope.ts`)是为了让**项目板**与**单个 WorkItem 的
 * 执行子图板**共用同一个组件(ADR 0083 §6)。
 * (原注释说「差别只在图节点不带 `priority`」—— 卡级 priority 已于 2026-08-11 整个退役,
 *  ADR 0112,两种来源现在连这一点差别都没有了。)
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
  board: BoardLike;
  onOpenCard?: (card: BoardCardBrief) => void;
}) {
  const total = BOARD_COLUMNS.reduce((sum, col) => sum + (board.columns[col]?.length ?? 0), 0);
  const anyTruncated = BOARD_COLUMNS.some((col) => board.truncated?.[col] === true);
  /*
   * 「权威确认的空板」是一句**很强**的断言,只有在真的什么都没被藏起来时才说得出口。
   * 被截断时六列一个卡都没有,恰恰说明**看不到的部分才是全部** —— 那时候更要
   * 把列和截断横幅照常渲染出来,而不是盖一句"确认为空"。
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
    // 可及名字用 `label`(工作项标题 / 项目板名),**不是**板的 slug ——
    // 一页上有 N 块板时,共用一个 "看板 one-creator" 等于 N 个没有名字的地标。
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
