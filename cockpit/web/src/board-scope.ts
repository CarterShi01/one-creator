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
 * WorkItem ↔ 看板的作用域层(纯函数,无 React)。
 *
 * ## 为什么需要它
 * 一个 WorkItem 对应一个 Storage Work Unit，也对应一个 Backlog project。
 * 三者共用 `(project, unit)`，因此板天然就是这个活的精确执行边界。
 *
 * ## ⚠️ 这是对 ADR 0083 §6 的**修订**,不是它的实现
 * §6 原文把两个入口分派成:**运行页 = 列表 ↔(项目)看板**、
 * **WorkItem 详情页 = 经 `root_card_ref` 下钻到自己的子图**,并明写"不把 DAG 上卷到
 * WorkItem 层"。本模块让**运行页的看板也按 WorkItem 切**,与 §6 的分派相反。
 * 这是 2026-08-02 创始人的显式裁定(见 one-creator ADR 0087),不是顺手改的。
 * 别再引用 §6 来"论证"这件事 —— 它论证的是反面。
 *
 * ## 卡集的来源与它的两条硬边界
 * `CardGraph` = 根卡 + 它**依赖的**全部祖先卡(contract/board.ts)。WorkItem 的子卡
 * 正是 root 的依赖,所以子图的卡集**近似**这个 WorkItem 的卡集。两条边界必须记住:
 *   ① **方向性**:root 的下游卡、以及不是 root 祖先的旁支卡,**不在图里**,
 *      因此也不会出现在这块板上;
 *   ② **两个读者、两个上限**:`execution_summary` 走
 *      `adapters/workitems.py`(per-workitem,limit 5000),而 `board_graphs` 走
 *      `adapters/kanban.py::graphs`(按 sink 卡枚举,node_limit 500、最多 20 张图)。
 *      **同一个 `subgraph()` 函数,不同的参数与枚举** —— 所以摘要计数与板上卡数
 *      完全可能对不上,别把它当成不可能而去 Hermes 那边查 bug。
 *
 * ## 三条不能省的诚实纪律
 * ① **"没有图"有四种不同的原因**,必须分开呈现 —— 全渲染成空板等于撒谎;
 * ② **图截断 ⇒ 六列全部标截断**:截断意味着任何一列都可能缺卡,只标一列是撒谎;
 * ③ **状态不成列的卡(archived / unknown)不能静默丢掉** —— 它们不进六列,但得有交代。
 */

const ROOT_RE = /^kanban:\/\/([^/]+\/[^/]+)\/([^/]+)$/;

/**
 * `BoardView` 真正需要的最小形状。`BoardProjection` 结构上满足它(补个 `label` 即可),
 * 所以项目板与子图板可以共用同一个组件。
 *
 * 卡用 `BoardCardBrief` —— 它本来就是 `BoardColumnCard`(板)与 `CardGraphNode`(图)
 * 的公共父型。
 *
 * ★ 2026-08-11(ADR 0112):原注释在这里解释「刻意不引入一个带可选 `priority` 的宽类型,
 *   否则将来谁渲染 `card.priority` 会顺利通过编译、然后对图来源的卡一律渲染空白」。
 *   **那个顾虑已经从根上消失** —— 卡级 priority 整个退役了,两种出境形状都不再带它。
 *   这段留着是因为它记的判据仍然成立:两条白名单在类型上该有差别就让它有,
 *   别用可选字段把差别抹平。下次再有类似字段,按这条判。
 */
export interface BoardLike {
  /** 这块板在界面上的名字。**必须唯一** —— N 块板共用一个可及名字等于没有名字。 */
  label: string;
  columns: Record<BoardColumn, BoardCardBrief[]>;
  truncated: Record<BoardColumn, boolean>;
}

/** `board/root_id` → 图。`null` = 图源不可达(**不是**"没有图")。 */
export type GraphIndex = Map<string, CardGraph> | null;

/** 建索引 —— 逐个 `find` 是 O(items × graphs),在渲染路径上白烧。 */
export function indexGraphs(graphs: CardGraph[] | null | undefined): GraphIndex {
  if (graphs == null) return null;
  return new Map(graphs.map((graph) => [`${graph.board}/${graph.root_id}`, graph]));
}

/**
 * 定位一个 WorkItem 的执行子图。
 *
 * 四个失败态**刻意分开**:它们对人的含义完全不同,而在此之前三者都被渲染成"什么都不显示"。
 * `no-root` 尤其要单列 —— partner 的 `root_card` 是被服务端裁掉的(principal.ts),
 * 把它和"绑定还没完成"混为一谈,会让人以为系统坏了。
 */
export type WorkItemGraph =
  | { kind: "ok"; graph: CardGraph }
  /** `root_card` 为 null:root 绑定未完成,或 partner 视角下 join key 被裁掉。 */
  | { kind: "no-root" }
  /** 图源这次不可达。**不是**"没有图"。 */
  | { kind: "source-down" }
  /** 源已答复,但索引里没有这个 root。原因不止一种,**不要在文案里断言是哪一种**。 */
  | { kind: "no-graph" };

export function rootPartsOf(item: WorkItemProjection): { board: string; rootId: string } | null {
  const match = ROOT_RE.exec(item.root_card?.href ?? "");
  return match ? { board: match[1], rootId: match[2] } : null;
}

/**
 * 这个活的板**就是它自己的板**吗?
 *
 * ADR 0087 修订之后新建的活是「一个 WorkItem 一块板」,此时板上的卡**就是**它的卡,
 * 六列即精确答案 —— 不需要子图近似,也就没有那一串近似带来的诚实话术。
 * 判据:`board = <project>/<unit>`，且 unit 以 `<WorkItem id>-` 开头；这是
 * WorkItem 创建契约机械派生的稳定身份，不接受旧项目板或单段板名。
 */
export function ownsBoard(item: WorkItemProjection): boolean {
  if (item.board == null) return false;
  const [project, unit, ...rest] = item.board.split("/");
  return rest.length === 0
    && item.project.href === `project://${project}`
    && unit.startsWith(`${item.id}-`);
}

/** 这个活的精确板(仅当它独占一块板时)。 */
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

/** 窄接口:只要图本身(给不需要区分失败原因的调用方)。 */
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
  /** `archived` / `unknown` —— 按契约它们**刻意不成列**,但不能因此消失。 */
  offColumn: BoardCardBrief[];
}

/**
 * 把一张执行子图投成六列看板。
 *
 * 列序恒取 `BOARD_COLUMNS`(Hermes 原序),空列照样占位 —— 板的形状不随数据跳动,
 * 人才能用位置记忆扫板(与 `BoardView` 的纪律一致)。
 */
export function boardFromGraph(graph: CardGraph, label: string): ScopedBoard {
  const columns = emptyColumns();
  const offColumn: BoardCardBrief[] = [];
  for (const card of graph.cards) {
    if (COLUMN_SET.has(card.status)) columns[card.status as BoardColumn].push(card);
    else offColumn.push(card);
  }
  // ★ 图截断 ⇒ 六列全部标截断。截断是整图级的事实,缺的卡可能落在任何一列;
  //   只标某一列会让另外五列看起来是完整的。
  const truncated = Object.fromEntries(
    BOARD_COLUMNS.map((col) => [col, graph.truncated]),
  ) as Record<BoardColumn, boolean>;
  return { board: { label, columns, truncated }, offColumn };
}

/** 把一块项目板转成 `BoardLike`(退路渲染用)。 */
export function boardFromProjection(board: BoardProjection): BoardLike {
  return { label: board.board, columns: board.columns, truncated: board.truncated };
}

export interface UnassignedReport {
  entries: { board: string; cards: BoardColumnCard[] }[];
  /**
   * 有 WorkItem 的图被截断 ⇒ **归属判断本身不可靠**:被截掉的卡确实属于某个 WorkItem,
   * 却会落进这份清单。此时文案必须软化成"归属未知",不能断言"不属于任何工作项"。
   */
  uncertain: boolean;
}

/**
 * 项目板上**不属于任何 WorkItem** 的卡。
 *
 * 按 workitem 切板之后,这些卡会从视野里整个消失 —— 而它们是真实存在的。
 * 静默丢掉就违反了本仓"未知不伪装成空"的纪律,所以单列一区如实交代。
 *
 * ★ 归属只能按 **WorkItem 的图** 算,不能按 `graphs` 全集算。
 *   `graph_roots()` 返回的是板上的 **sink 卡**,而 sink ≠ WorkItem 的 root ——
 *   一张非 workitem 图里的卡若被算成"已归属",它会**两边都不出现**:
 *   没有 workitem 指向那张图所以没人渲染它,又被这里当已归属排除掉。
 *   那恰好是本函数要防的"把有显示成没有"。
 */
export function unassignedCards(
  boards: BoardProjection[] | null | undefined,
  index: GraphIndex,
  workitems: WorkItemProjection[] | null | undefined,
): UnassignedReport {
  const empty: UnassignedReport = { entries: [], uncertain: false };
  if (boards == null || boards.length === 0) return empty;
  // 图源不可达时**不做这个判断** —— 那样会把"不知道归属"说成"无归属"。
  if (index == null || workitems == null) return empty;
  const covered = new Set<string>();
  // 独占板整块都有主 —— 板名就是归属,不必逐卡算,也不受子图截断影响。
  const ownedBoards = new Set(
    workitems.filter(ownsBoard).map((item) => item.board as string),
  );
  let uncertain = false;
  for (const item of workitems) {
    if (ownsBoard(item)) continue;   // 独占板已整块归属,不用走子图近似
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
