import { useMemo } from "react";
import {
  Activity, ChevronRight, CircleDot, History, LayoutGrid, ListTree, Mail, Plus, UserRound, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { WorkItemProjection } from "../../../contract/work-item";
import type { BoardCardBrief, BoardProjection, CardGraph } from "../../../contract/board";
import type { RecordProjection } from "../../../contract/receipt";
import { BoardView } from "./BoardView";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { RecordsDrawer, type MemoryCandidate, type RecordProjectOption } from "./RecordsDrawer";
import { workItemKey } from "../workitem-key";
import { WorkItemLabels } from "./WorkItemLabels";
import { byWorkItemPriority, foreignOwner, workItemLabel, workItemPriority, WORK_ITEM_ROW_DIMENSIONS } from "../work-item-labels";
import {
  boardFromGraph, boardFromProjection, exactBoardOf, indexGraphs, lookupWorkItemGraph,
  rootPartsOf, unassignedCards,
  type GraphIndex, type UnassignedReport, type WorkItemGraph,
} from "../board-scope";
import {
  HOLDER_LABEL, HOLDERS, holderOf, isHolderFilter, isLifecycleFilter,
  LIFECYCLE_LABEL, lifecycleLensOf, matchesLifecycleLens,
  type LifecycleFilter, type LifecycleLens, type WorkItemHolder,
} from "../work-item-lifecycle";
import { useParam, useParamBatch } from "../url";

const EXECUTION_LABEL: Record<WorkItemProjection["execution_state"], string> = {
  pending: "绑定中",
  ready: "待启动",
  running: "进行中",
  blocked: "阻塞",
  "awaiting-acceptance": "待整体验收",
  completed: "已完成",
  canceled: "已取消",
  unknown: "未知",
};

const LENSES: { key: LifecycleLens; label: string; hint: string }[] = [
  { key: "open", label: "未收束", hint: "还没完成整体验收的工作项" },
  { key: "blocked", label: "阻塞", hint: "执行阻塞或等待整体验收" },
  { key: "working", label: "进行中", hint: "Backlog root graph 正在推进" },
  { key: "queued", label: "待启动", hint: "等待 root 绑定或可运行 Card" },
  { key: "done", label: "已完成", hint: "已完成整体验收" },
  { key: "ended", label: "已终止", hint: "业务已取消" },
  { key: "unknown", label: "未归因", hint: "执行图不可用或不完整" },
];

const HOLDER_ICON: Record<WorkItemHolder, LucideIcon> = {
  human: UserRound,
  system: CircleDot,
};

function exceptionLabel(item: WorkItemProjection["exceptions"][number]): string {
  switch (item.kind) {
    case "binding-failed": return "Root Card 绑定失败";
    case "graph-unavailable": return "Backlog 执行图不可用";
    case "blocked-cards": return `${item.count} 张 Card 阻塞`;
    case "graph-truncated": return "执行计数不完整";
    case "unknown-card-status": return `${item.count} 张 Card 状态未知`;
  }
}

const OPEN_SECTIONS: LifecycleFilter[] = ["blocked", "working", "queued", "unknown"];

const NO_UNASSIGNED: UnassignedReport = { entries: [], uncertain: false };

export function WorkItemsDomain({
  workitems,
  boards,
  graphs,
  onOpenBoardCard,
  onOpenWorkItem,
  records,
  recordProjects,
  onRemember,
  onCreate,
  messageCounts,
  onOpenMessages,
  me,
}: {
  workitems: WorkItemProjection[] | null;
  /** 项目板(Card 层)。`null` = 源不可达;`undefined` = 本次不提供。 */
  boards?: BoardProjection[] | null;
  /** Card 执行子图 —— **按 WorkItem 切板的依据**(ADR 0087)。`null` = 源不可达。 */
  graphs?: CardGraph[] | null;
  /** 第二个参数是卡所在的板 —— 卡详情端点要 `board + id` 两个,只给 id 打不开抽屉。 */
  onOpenBoardCard?: (card: BoardCardBrief, board: string) => void;
  onOpenWorkItem: (item: WorkItemProjection) => void;
  /** 回执历史。`null` = 源不可达 —— 与「没有回执」是两回事,抽屉里分开报。 */
  records?: RecordProjection[] | null;
  recordProjects?: RecordProjectOption[];
  onRemember?: (candidate: MemoryCandidate) => void;
  onCreate?: () => void;
  messageCounts?: Map<string, number>;
  onOpenMessages?: (workitemId: string) => void;
  /**
   * 当前用户 id(实施计划 W5)。用来判"这件活是不是别人的"并挂归属徽标。
   * `null`/缺省 = 判不出 → 一个徽标都不挂(宁可不标,不误标)。
   */
  me?: string | null;
}) {
  const [stateRaw] = useParam("st");
  const [holderRaw] = useParam("hold");
  const [viewRaw, setView] = useParam("bv");
  const [histRaw, setHist] = useParam("hist");
  const [projRaw, setProj] = useParam("proj");
  // 从 WorkItem 详情下钻进来的作用域(ADR 0087)。**不叫 `wi`** —— 那个键已被收件箱的
  // 工作项预筛占用,同名不同义会在共享链接里互相串味。
  const [scopeRaw] = useParam("wib");
  const patch = useParamBatch();
  const lens: LifecycleLens = isLifecycleFilter(stateRaw) ? stateRaw : "open";
  const holder: WorkItemHolder | null = isHolderFilter(holderRaw) ? holderRaw : null;
  // 看板镜头要么有项目板、要么有执行图就该存在 —— 两个源**各自独立可空**,
  // 只看 boards 会在"图健在、板列不到"时白白藏掉一整面能画的板。
  const boardable = boards !== undefined || graphs !== undefined;
  const onBoard = boardable && viewRaw === "board";
  // 历史是**二级面**:只在被打开时才存在。`records === undefined` = 本次不提供历史镜头。
  const historyable = records !== undefined;
  const onHistory = historyable && histRaw === "1";

  /*
   * ── hooks 必须全部在任何条件返回之前 ──
   * 索引化:逐个 `find` 是 O(items × graphs),而这条路每次重渲染都会走
   * (开关抽屉、开命令面板、每次快照轮询都会重渲染本组件)。
   */
  const graphIndex: GraphIndex = useMemo(() => indexGraphs(graphs), [graphs]);
  const unassigned = useMemo(
    () => (onBoard && !scopeRaw ? unassignedCards(boards, graphIndex, workitems) : NO_UNASSIGNED),
    [onBoard, scopeRaw, boards, graphIndex, workitems],
  );
  const derived = useMemo(() => {
    if (workitems == null) return null;
    const byLens = workitems.filter((item) => matchesLifecycleLens(item, lens));
    const visible = byWorkItemPriority(
      holder == null ? byLens : byLens.filter((item) => holderOf(item) === holder),
      (item) => item.labels,
    );
    const counts = new Map<LifecycleLens, number>(
      LENSES.map((entry) => [entry.key, workitems.filter((c) => matchesLifecycleLens(c, entry.key)).length]),
    );
    const holderCounts = new Map<WorkItemHolder, number>(
      HOLDERS.map((cand) => [cand, byLens.filter((item) => holderOf(item) === cand).length]),
    );
    const sections = lens === "open"
      ? OPEN_SECTIONS
        .map((key) => ({ key, items: visible.filter((item) => lifecycleLensOf(item) === key) }))
        .filter((section) => section.items.length > 0)
      : [];
    // 能不能按工作项切板,取决于**有没有 join key**。partner 的 `root_card` 是被服务端
    // 裁掉的(principal.ts),所以对 partner 恒为 false —— 必须走项目板退路,
    // 而不是给他 N 个灰盒子(那等于把「有卡」显示成「没有」)。
    const sliceable = workitems.some((item) => rootPartsOf(item) != null);
    return { byLens, visible, counts, holderCounts, sections, sliceable };
  }, [workitems, lens, holder]);

  const createAction = onCreate ? (
    <button type="button" className="oc-btn action-primary" onClick={onCreate}>
      <Plus size={13} aria-hidden />新建工作项
    </button>
  ) : undefined;
  // 「记录」原是一级频道,现降为本页二级抽屉 —— 所以这个按钮**不再是 oc-mobile-only**:
  // 降级之后它是历史的**唯一**入口,桌面端藏起来等于把整个面藏掉。
  const recordsAction = historyable ? (
    <button type="button" className="oc-btn" aria-expanded={onHistory} onClick={() => setHist(onHistory ? "" : "1")}>
      <History size={13} aria-hidden />历史记录
    </button>
  ) : undefined;
  const drawer = onHistory ? (
    <RecordsDrawer
      records={records ?? null}
      projects={recordProjects ?? []}
      project={projRaw || null}
      onProject={(next) => setProj(next ?? "")}
      onClose={() => setHist("")}
      // 「沉淀为项目记忆」会拉起意图撰写器,而本抽屉是 z-index 70 的浮层 ——
      // 不先关掉,撰写器就被压在遮罩底下点不动(e2e 里表现为 pointer events 被拦截)。
      onRemember={onRemember && ((candidate) => { setHist(""); onRemember(candidate); })}
    />
  ) : null;
  // 分辨率切换:业务(WorkItem 列表)↔ 执行(Card 看板)。改的是**看同一批活的粒度**,
  // 不是换页面 —— 所以走 replace,不往后退栈里塞一层。
  // 切回列表时**必须一并清掉 `wib`**:作用域只作用于看板,留着它会让列表顶上
  // 挂一条"只看工作项 X"的横幅,而列表根本没按它筛 —— 那是界面在撒谎。
  const viewAction = boardable ? (
    <div className="oc-segments" role="group" aria-label="分辨率">
      <button
        type="button"
        className={`oc-btn${onBoard ? "" : " active"}`}
        aria-pressed={!onBoard}
        onClick={() => patch({ bv: null, wib: null }, { replace: true })}
      >
        <ListTree size={13} aria-hidden />工作项
      </button>
      <button
        type="button"
        className={`oc-btn${onBoard ? " active" : ""}`}
        aria-pressed={onBoard}
        onClick={() => setView("board")}
      >
        <LayoutGrid size={13} aria-hidden />看板
      </button>
    </div>
  ) : undefined;
  const actions = (createAction || recordsAction || viewAction)
    ? <div className="flex items-center gap-2">{viewAction}{recordsAction}{createAction}</div>
    : undefined;

  const select = (nextLens: LifecycleLens, nextHolder: WorkItemHolder | null): void => {
    patch({ st: nextLens === "open" ? null : nextLens, hold: nextHolder }, { replace: true });
  };

  const scopedItem = scopeRaw && workitems ? workitems.find((item) => item.id === scopeRaw) ?? null : null;
  const holderRowVisible = lens !== "done" && lens !== "ended";

  // 两排筛选:**两个分辨率共用**,常驻顶部。它们曾被看板的 early return 整排吃掉,
  // 于是"切到看板"看起来像"筛选功能被删了"。计数要 workitems 才算得出,
  // 所以业务源不可达时不渲染 —— 那是"算不出",不是"筛没了"。
  const filterRows = derived && workitems && workitems.length > 0 ? (
    <>
      <div className="mb-0.5 flex flex-wrap items-center gap-1.5" role="group" aria-label="生命周期">
        {LENSES.map((item) => {
          const count = derived.counts.get(item.key) ?? 0;
          if (item.key === "unknown" && count === 0) return null;
          return (
            <button
              key={item.key}
              type="button"
              className="oc-lens"
              aria-pressed={lens === item.key}
              disabled={count === 0 && item.key !== "open"}
              title={item.hint}
              onClick={() => select(item.key, holder)}
            >
              {item.label}<span className="mono" style={{ color: "var(--muted)" }}>{count}</span>
            </button>
          );
        })}
      </div>
      {holderRowVisible && (
        <div className="mb-1 flex flex-wrap items-center gap-1.5" aria-label="持球者">
          <button type="button" className="oc-chip" aria-pressed={holder === null}
            onClick={() => select(lens, null)} title="不按持球者筛">全部</button>
          {HOLDERS.map((candidate) => {
            const count = derived.holderCounts.get(candidate) ?? 0;
            const Icon = HOLDER_ICON[candidate];
            return (
              <button
                key={candidate}
                type="button"
                className="oc-chip"
                aria-pressed={holder === candidate}
                disabled={count === 0}
                onClick={() => select(lens, holder === candidate ? null : candidate)}
                title={`只看${HOLDER_LABEL[candidate]}持球的工作项`}
              >
                <Icon size={12} aria-hidden />{HOLDER_LABEL[candidate]}
                <span className="mono" style={{ color: "var(--muted)" }}>{count}</span>
              </button>
            );
          })}
          {holder && <button type="button" className="oc-btn ml-1" onClick={() => select(lens, null)}><X size={12} aria-hidden />清除</button>}
        </div>
      )}
    </>
  ) : null;

  // ── 看板分辨率(ADR 0087:一个 WorkItem 一块板)──
  // 它**不依赖 WorkItem 投影可达**的那两个早退:业务层挂了不代表执行层看不了,
  // 而"现在什么在跑/被挡"恰恰是业务层挂掉时最该看得见的东西。
  if (onBoard) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="任务" actions={actions} />
        {filterRows}
        {scopeRaw && (
          <div className="flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--muted)" }}>
            <span>只看工作项:{scopedItem?.title ?? scopeRaw}</span>
            <button type="button" className="oc-btn" onClick={() => patch({ wib: null }, { replace: true })}>
              <X size={12} aria-hidden />看全部
            </button>
          </div>
        )}
        <BoardLens
          me={me}
          items={scopeRaw ? (scopedItem ? [scopedItem] : []) : derived?.visible ?? []}
          index={graphIndex}
          boards={boards}
          unassigned={unassigned}
          scoped={Boolean(scopeRaw)}
          sliceable={derived?.sliceable ?? false}
          onOpenCard={onOpenBoardCard}
          onOpenWorkItem={onOpenWorkItem}
        />
        {drawer}
      </section>
    );
  }

  if (workitems == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="任务" actions={actions} />
        <EmptyState icon={Activity} tone="bad" title="WorkItem 源不可用" hint="未知没有被伪装成空列表。" />
        {drawer}
      </section>
    );
  }
  if (workitems.length === 0 || derived == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="任务" actions={actions} />
        <EmptyState icon={Activity} tone="good" title="当前没有工作项" hint="WorkItem Store 已查询完成。" />
        {drawer}
      </section>
    );
  }

  const { visible, sections } = derived;

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="任务" actions={actions} />
      {filterRows}

      {visible.length === 0 ? (
        <EmptyState icon={Activity} tone="good" title="这一档现在是空的" hint="筛选计数与列表来自同一份 WorkItem 投影。" />
      ) : lens === "open" ? (
        <div className="grid gap-5">
          {sections.map((section) => (
            <section key={section.key} className="grid gap-2" aria-label={section.key === "unknown" ? "未归因" : LIFECYCLE_LABEL[section.key]}>
              <div className="flex items-center gap-2">
                <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>{section.key === "unknown" ? "未归因" : LIFECYCLE_LABEL[section.key]}</h2>
                <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{section.items.length}</span>
              </div>
              <div className="grid gap-2">{section.items.map((item) => (
                <WorkItemRow
                  key={workItemKey(item)}
                  item={item}
                  onOpen={() => onOpenWorkItem(item)}
                  messageCount={messageCounts?.get(item.id) ?? 0}
                  onOpenMessages={onOpenMessages ? () => onOpenMessages(item.id) : undefined}
                />
              ))}</div>
            </section>
          ))}
        </div>
      ) : (
        <div className="grid gap-2">{visible.map((item) => (
          <WorkItemRow
            key={workItemKey(item)}
            item={item}
            onOpen={() => onOpenWorkItem(item)}
            messageCount={messageCounts?.get(item.id) ?? 0}
            onOpenMessages={onOpenMessages ? () => onOpenMessages(item.id) : undefined}
          />
        ))}</div>
      )}
      {drawer}
    </section>
  );
}

/**
 * 「没有图」的三种原因 —— 对人的含义完全不同,**不能都渲染成空板**。
 *
 * ★ `no-graph` 的文案刻意**不断言原因**:图源那边既有"孤立 root 不成图",
 *   也有"整份快照最多只发 20 张图"(且那个上限**不带任何标志**),
 *   从前端分不出是哪一种。写死其中一个 = 把猜测说成事实。
 */
const GRAPH_GAP: Record<Exclude<WorkItemGraph["kind"], "ok">, { title: string; hint: string; bad: boolean }> = {
  "no-root": {
    title: "还没有 root Card,圈不出这个工作项的卡",
    hint: "root 绑定未完成,或当前身份看不到这个字段 —— 没有它就没有「哪些卡属于这个活」的依据。这不是空板。",
    bad: false,
  },
  "source-down": {
    title: "执行图源不可用",
    hint: "这不是「这个活没有卡」—— 是这次查不到。",
    bad: true,
  },
  "no-graph": {
    title: "快照里没有这个工作项的执行图",
    hint: "可能是它的 root 不成图,也可能是本次快照的图条数上限把它截在外面 —— 这两种从这里分不出来。可刷新快照或让手经 Brain 查询。",
    bad: false,
  },
};

/**
 * 看板分辨率 —— **一个 WorkItem 一块板**(ADR 0087)。
 *
 * ⚠️ 这是对 **ADR 0083 §6 的修订**(§6 把项目板派给运行页、把子图派给详情页),
 *    依据是 2026-08-02 创始人的显式裁定。别再引用 §6 来论证它。
 *
 * ★ 刻意**不**在板头上重复 `execution_summary` 的计数:那份计数把 triage/todo 折进了
 *   ready(Brain 侧 `_STATUS_ALIAS`),而六列是不折的 —— 并排放会得到两个对不上的数。
 */
function BoardLens({
  items, index, boards, unassigned, scoped, sliceable, onOpenCard, onOpenWorkItem, me,
}: {
  items: WorkItemProjection[];
  index: GraphIndex;
  boards?: BoardProjection[] | null;
  unassigned: UnassignedReport;
  scoped: boolean;
  sliceable: boolean;
  onOpenCard?: (card: BoardCardBrief, board: string) => void;
  onOpenWorkItem: (item: WorkItemProjection) => void;
  me?: string | null;
}) {
  // 图源整体不可达 → **一条**消息,不是每个工作项各喊一遍同一件事。
  if (index == null) {
    return (
      <div className="grid gap-5">
        <EmptyState icon={Activity} tone="bad" title="执行图源不可用"
          hint="按工作项切板要靠执行图,这次查不到。下面退回项目板 —— 粒度更粗,但它是真的。" />
        <ProjectBoards boards={boards} onOpenCard={onOpenCard} />
      </div>
    );
  }
  // 没有任何 join key(partner 的 root_card 被服务端裁掉,或绑定都还没完成)
  // → 切不了就说切不了,并给出粒度更粗的真答案,而不是 N 个"没有 root Card"的灰盒子。
  if (!sliceable) {
    return (
      <div className="grid gap-5">
        <EmptyState icon={LayoutGrid} title="无法按工作项切分看板"
          hint="当前没有任何工作项带 root Card(绑定未完成,或当前身份看不到这个字段)。下面是项目板。" />
        <ProjectBoards boards={boards} onOpenCard={onOpenCard} />
      </div>
    );
  }
  if (items.length === 0) {
    return (
      <EmptyState icon={Activity} tone="good"
        title={scoped ? "这个工作项不在当前投影里" : "这一档现在是空的"}
        hint="看板按工作项切分,所以这里跟着上面的筛选走。" />
    );
  }
  return (
    <div className="grid gap-5">
      {items.map((item) => (
        <WorkItemBoard key={workItemKey(item)} item={item} index={index} boards={boards}
          onOpenCard={onOpenCard} onOpenWorkItem={onOpenWorkItem} me={me} />
      ))}
      {unassigned.entries.map((entry) => (
        <section key={entry.board} className="grid gap-2" aria-label={`未归属工作项的卡 ${entry.board}`}>
          <div className="flex items-center gap-2">
            <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>
              板 {entry.board} · {unassigned.uncertain ? "归属未知的卡" : "未归属任何工作项的卡"}
            </h2>
            <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{entry.cards.length}</span>
          </div>
          {/*
            这些卡真实存在于项目板上,却没被任何 WorkItem 的子图圈住。按工作项切板会让
            它们整个消失 —— 静默丢掉就是把"有"显示成"没有"。
            不可点是**结构性**的:卡详情端点只认得出现在某张子图里的卡,点了必然 404。
            ★ 只要有一张图被截断,这份清单就**不能断言**"不属于任何工作项" ——
              被截掉的卡确实有主,只是没被投影出来。
          */}
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
            {unassigned.uncertain
              ? "有工作项的执行图被截断,所以这几张卡的归属算不准 —— 它们可能本就属于上面某个工作项。卡详情端点也够不到它们,要操作请让手经 Brain 定位。"
              : "这些卡不在任何工作项的执行子图里,所以没有归属的工作项;卡详情端点也够不到它们。要操作请让手经 Brain 定位。"}
          </p>
          <ul className="m-0 flex flex-wrap gap-2 p-0" style={{ listStyle: "none" }}>
            {entry.cards.map((card) => (
              <li key={card.id}>
                <span className="oc-tag" title={card.title}>
                  <span className="mono">#{card.id}</span> {card.title}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/** 项目板退路 —— 切不动的时候给的那份粒度更粗、但确凿的答案。 */
function ProjectBoards({ boards, onOpenCard }: {
  boards?: BoardProjection[] | null;
  onOpenCard?: (card: BoardCardBrief, board: string) => void;
}) {
  if (boards === undefined) return null;
  if (boards === null) {
    return (
      <EmptyState icon={Activity} tone="bad" title="项目板源也不可用"
        hint="这不是「板上没有卡」—— 是这次查不到。未知没有被伪装成空板。" />
    );
  }
  // 「权威确认为空」与「查不到」必须分开 —— 这一档曾在改版中整个丢掉过。
  if (boards.length === 0) {
    return <EmptyState icon={Activity} tone="good" title="没有看板" hint="权威确认为空。" />;
  }
  return (
    <>
      {boards.map((board) => (
        <section key={board.board} className="grid gap-2" aria-label={`项目板 ${board.board}`}>
          <h3 className="m-0 text-[12px] font-semibold mono" style={{ color: "var(--ink-dim)" }}>{board.board}</h3>
          <BoardView
            board={boardFromProjection(board)}
            onOpenCard={onOpenCard ? (card) => onOpenCard(card, board.board) : undefined}
          />
        </section>
      ))}
    </>
  );
}

function WorkItemBoard({ item, index, boards, onOpenCard, onOpenWorkItem, me }: {
  item: WorkItemProjection;
  index: GraphIndex;
  boards?: BoardProjection[] | null;
  onOpenCard?: (card: BoardCardBrief, board: string) => void;
  onOpenWorkItem: (item: WorkItemProjection) => void;
  /** 当前用户 id;用来判"这件活是不是别人的"(实施计划 W5)。 */
  me?: string | null;
}) {
  // ① 精确路径:这个活独占一块板 → 板上的卡**就是**它的卡,六列即答案。
  const exact = exactBoardOf(item, boards);
  // ② 降级路径:板详情源暂不可用时,用 root 执行子图保留有界可见性。
  const found = exact ? null : lookupWorkItemGraph(item, index);
  return (
    <section className="grid gap-2" aria-label={`工作项看板 ${item.title}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>{item.title}</h2>
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>{item.project.label}</span>
        {/*
          归属徽标(实施计划 W5)—— **只在不是自己的活时出现**。
          共享项目里绝大多数活是你自己的,给每件都挂徽标等于没有徽标;
          真正要一眼看出来的恰恰是那几件别人的:你**只能看,不能领**
          (动作在响应里就不下发,不是在这里 disable)。
        */}
        {(() => {
          const other = foreignOwner(item, me);
          return other ? (
            <span className="oc-tag" style={{ color: "var(--muted)", borderColor: "var(--line)" }}
              title={`这是 ${other} 的活 —— 你能看见它(同一个项目),但领不到、也改不了`}>
              {other} 的活
            </span>
          ) : null;
        })()}
        {/*
          两种读源必须**看得出来**。子图近似当成完整板用,人就会照着一份可能缺卡的板做决定 ——
          而这块板恰恰长得跟精确的一模一样,不标就分不出。
        */}
        {!exact && (
          <span className="oc-tag" style={{ color: "var(--muted)", borderColor: "var(--line)" }}
            title="完整板详情暂不可用,卡集由 root 执行子图近似圈出:只含 root 的祖先,可能漏掉旁支卡">
            子图近似
          </span>
        )}
        <button type="button" className="oc-icon-btn" onClick={() => onOpenWorkItem(item)}
          aria-label={`查看工作项详情:${item.title}`} title="查看工作项详情">
          <ChevronRight size={15} aria-hidden />
        </button>
      </div>
      {exact ? (
        <BoardView
          board={{ ...boardFromProjection(exact), label: item.title }}
          onOpenCard={onOpenCard ? (card) => onOpenCard(card, exact.board) : undefined}
        />
      ) : found && found.kind === "ok" ? (
        <WorkItemBoardBody graph={found.graph} label={item.title} onOpenCard={onOpenCard} />
      ) : (
        <EmptyState
          icon={LayoutGrid}
          tone={found && GRAPH_GAP[found.kind].bad ? "bad" : "neutral"}
          title={found ? GRAPH_GAP[found.kind].title : GRAPH_GAP["no-graph"].title}
          hint={found ? GRAPH_GAP[found.kind].hint : GRAPH_GAP["no-graph"].hint}
        />
      )}
    </section>
  );
}

function WorkItemBoardBody({ graph, label, onOpenCard }: {
  graph: CardGraph;
  label: string;
  onOpenCard?: (card: BoardCardBrief, board: string) => void;
}) {
  const { board, offColumn } = useMemo(() => boardFromGraph(graph, label), [graph, label]);
  return (
    <>
      <BoardView
        board={board}
        onOpenCard={onOpenCard ? (card) => onOpenCard(card, graph.board) : undefined}
      />
      {offColumn.length > 0 && (
        <p className="m-0 text-xs" role="status" style={{ color: "var(--muted)" }}>
          另有 {offColumn.length} 张卡不在六列内(已归档,或状态未被识别)—— 六列刻意不收它们,但它们确实存在。
        </p>
      )}
    </>
  );
}

function WorkItemRow({ item, onOpen, messageCount, onOpenMessages }: {
  item: WorkItemProjection;
  onOpen: () => void;
  messageCount: number;
  onOpenMessages?: () => void;
}) {
  const lifecycle = lifecycleLensOf(item);
  const terminal = lifecycle === "done" || lifecycle === "ended";
  const holder = holderOf(item);
  const HolderIcon = holder ? HOLDER_ICON[holder] : null;
  const roles = item.current_roles?.map((role) => role.label).join(", ") || "Role 不可知";
  const progress = item.execution_summary.total == null
    ? "Card 数未知"
    : `${item.execution_summary.done ?? 0}/${item.execution_summary.total} Card 完成`;
  const anchor = item.context ?? item.artifact_index ?? item.root_card;
  return (
    <article className="oc-run-row">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="truncate" style={{ color: "var(--ink)" }}>{item.title}</strong>
          {terminal && <span className="oc-tag">{EXECUTION_LABEL[item.execution_state]}</span>}
          {!terminal && holder === "human" && <span className="oc-tag" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}><UserRound size={11} aria-hidden />等我</span>}
          {!terminal && holder === "system" && HolderIcon && <span className="oc-tag oc-holder-quiet" title="系统推进" aria-label="系统推进"><HolderIcon size={11} aria-hidden /></span>}
          {!terminal && <WorkItemLabels labels={item.labels} only={WORK_ITEM_ROW_DIMENSIONS} compact noteworthyOnly />}
          {!terminal && workItemPriority(item.labels) == null && <span className="oc-tag" style={{ color: "var(--muted)", borderColor: "var(--line)" }}>未分级</span>}
        </div>
        <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span>{item.project.label}</span><span>{roles}</span>
          <span>{progress}{item.execution_summary.complete ? "" : " · 不完整"}</span>
          {!terminal && item.labels?.horizon && <span>{workItemLabel(item.labels.horizon)}</span>}
          {item.exceptions[0] && <span style={{ color: "var(--warn)" }}>{exceptionLabel(item.exceptions[0])}</span>}
          {item.updated_at && <time dateTime={item.updated_at}>{item.updated_at}</time>}
        </div>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {anchor && <RefLink refItem={anchor} />}
        {messageCount > 0 && onOpenMessages && (
          <button type="button" className="oc-tag oc-msg-badge" onClick={onOpenMessages}
            title={`${messageCount} 条消息指向这个工作项`} aria-label={`查看指向此工作项的 ${messageCount} 条消息`}>
            <Mail size={11} aria-hidden />{messageCount}
          </button>
        )}
        <button type="button" className="oc-icon-btn" onClick={onOpen}
          aria-label={`查看工作项详情:${item.title}`} title="查看工作项详情"><ChevronRight size={15} aria-hidden /></button>
      </div>
    </article>
  );
}
