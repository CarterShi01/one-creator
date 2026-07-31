import type { BrainSnapshot } from "../../contract/snapshot.js";
import type { CardGraph, CardGraphNode, BoardCardStatus } from "../../contract/board.js";
import { BOARD_CARD_STATUS } from "../../contract/board.js";

/**
 * 看板面投影(Card 层)—— ADR 0083。
 *
 * Brain 侧已经做过归并与白名单(`brain-mcp/gate/egress.py::card_graph`),这里**不重做**,
 * 只做两件本层该做的事:
 *   ① 可用性语义保真 —— `undefined`(源不可达)→ `null`,`[]`(确认没有图)原样;
 *   ② 纵深校验 —— 状态值必须落在契约闭集里,越界一律 `unknown`(不信上游,也不猜)。
 *
 * 刻意**不做**的事:不算依赖、不排版、不合并到 WorkItem 层。布局靠 `depth`,前端自己按层画。
 */

function toStatus(raw: unknown): BoardCardStatus {
  return (BOARD_CARD_STATUS as readonly string[]).includes(String(raw))
    ? (raw as BoardCardStatus)
    : "unknown";
}

function toNode(raw: CardGraphNode): CardGraphNode {
  return {
    id: String(raw.id),
    title: String(raw.title ?? ""),
    assignee: raw.assignee ?? null,
    status: toStatus(raw.status),
    // run_id 必须原样透传:写动作靠它做 run-id 守卫(ADR 0010)。
    // 拿不到就是 null,**不是 0** —— 0 是一个真实的 run id 形状,会让守卫误判。
    run_id: typeof raw.run_id === "number" ? raw.run_id : null,
    depth: Number.isFinite(raw.depth) ? Math.max(0, Math.trunc(raw.depth)) : 0,
  };
}

function toGraph(raw: CardGraph): CardGraph {
  const cards = (raw.cards ?? []).map(toNode);
  const known = new Set(cards.map((card) => card.id));
  return {
    board: String(raw.board ?? ""),
    root_id: String(raw.root_id),
    cards,
    // 悬空边 Brain 已丢过一次;这里再挡一次 —— 画出指向虚空的线比少一条边糟糕得多。
    links: (raw.links ?? []).filter((link) => known.has(link.parent) && known.has(link.child)),
    truncated: Boolean(raw.truncated),
  };
}

/**
 * `undefined` = Brain 侧该源不可达 → `null`(前端渲染源故障)。
 * `[]` = 查过了、一张图都没有 → `[]`(前端渲染空态)。**两者不许混。**
 */
export function buildBoardGraphs(snap: BrainSnapshot): CardGraph[] | null {
  if (snap.board_graphs == null) return null;
  return snap.board_graphs.map(toGraph);
}

/**
 * Partner 裁剪:只留可见 board 的图。
 *
 * 与 runs 同法 —— 判据是 board 归属,不是"图里有没有敏感字段"(图本来就 metadata-only)。
 * 源不可达(`null`)时原样透传 `null`,不要变成 `[]`:那会把"看不了"谎报成"没有"。
 */
export function sanitizeBoardGraphs(
  graphs: CardGraph[] | null,
  boards: Set<string>,
): CardGraph[] | null {
  return graphs?.filter((graph) => boards.has(graph.board)) ?? graphs;
}
