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
  { key: "open", label: "未完成", hint: "所有尚未完成业务验收的工作" },
  { key: "blocked", label: "等我处理", hint: "执行阻塞或等待整体验收" },
  { key: "working", label: "执行中", hint: "执行看板正在推进" },
  { key: "queued", label: "待启动", hint: "等待 root 绑定或可运行 Card" },
  { key: "done", label: "已完成", hint: "已完成整体验收" },
  { key: "ended", label: "已终止", hint: "业务已取消" },
  { key: "unknown", label: "未归因", hint: "执行图不可用或不完整" },
];

const PRIMARY_LENSES = new Set<LifecycleLens>(["open", "blocked", "done"]);

const HOLDER_ICON: Record<WorkItemHolder, LucideIcon> = {
  human: UserRound,
  system: CircleDot,
};

function exceptionLabel(item: WorkItemProjection["exceptions"][number]): string {
  switch (item.kind) {
    case "binding-failed": return "Root Card 绑定失败";
    case "graph-unavailable": return "执行图暂不可用";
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
  /** The project board, card layer. `null` means the source is
  unreachable; `undefined` means not provided this time. */
  boards?: BoardProjection[] | null;
  /** The card execution subgraph, the basis for slicing the board by
  WorkItem. `null` means the source is unreachable. */
  graphs?: CardGraph[] | null;
  /** The second argument is the card's board — the card-detail endpoint
  needs both board and id; id alone cannot open the drawer. */
  onOpenBoardCard?: (card: BoardCardBrief, board: string) => void;
  onOpenWorkItem: (item: WorkItemProjection) => void;
  /** Receipt history. `null` means the source is unreachable, a different
  case from "no receipts," reported separately in the drawer. */
  records?: RecordProjection[] | null;
  recordProjects?: RecordProjectOption[];
  onRemember?: (candidate: MemoryCandidate) => void;
  onCreate?: () => void;
  messageCounts?: Map<string, number>;
  onOpenMessages?: (workitemId: string) => void;
  /**
   * The current user id, used to judge whether a piece of work belongs to
   * someone else and attach an ownership badge. `null`/absent means
   * unjudgeable, so no badge is shown at all — better unmarked than
   * mismarked.
   */
  me?: string | null;
}) {
  const [stateRaw] = useParam("st");
  const [holderRaw] = useParam("hold");
  const [viewRaw, setView] = useParam("bv");
  const [histRaw, setHist] = useParam("hist");
  const [projRaw, setProj] = useParam("proj");
  // scope drilled in from a WorkItem detail view. Not named the same as the
  // inbox's work-item pre-filter key — reusing that name with a different
  // meaning would cross-contaminate shared links
  const [scopeRaw] = useParam("wib");
  const patch = useParamBatch();
  const lens: LifecycleLens = isLifecycleFilter(stateRaw) ? stateRaw : "open";
  const holder: WorkItemHolder | null = isHolderFilter(holderRaw) ? holderRaw : null;
  // the board lens should exist if either the project board or the
  // execution graph is present — the two sources are independently
  // nullable, and checking boards alone would hide an entire drawable board
  // in the case where the graph is healthy but the board list failed
  const boardable = boards !== undefined || graphs !== undefined;
  const onBoard = boardable && viewRaw === "board";
  // history is a secondary surface, existing only when opened;
  // records === undefined means the history lens is not provided this time
  const historyable = records !== undefined;
  const onHistory = historyable && histRaw === "1";

  /*
   * All hooks must run before any conditional return.
   * Indexed rather than repeated `find` calls, which would be
   * O(items x graphs) on a path that runs every re-render (opening a
   * drawer, opening the command palette, every snapshot poll re-renders
   * this component).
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
    // whether the board can be sliced by work item depends on having a join
    // key. A partner's root_card is stripped server-side, so this is always
    // false for a partner — the project-board fallback must be used instead
    // of showing N grayed-out boxes, which would display "has cards" as
    // "has none"
    const sliceable = workitems.some((item) => rootPartsOf(item) != null);
    return { byLens, visible, counts, holderCounts, sections, sliceable };
  }, [workitems, lens, holder]);

  const createAction = onCreate ? (
    <button type="button" className="oc-btn action-primary" onClick={onCreate}>
      <Plus size={13} aria-hidden />新建工作项
    </button>
  ) : undefined;
  // "records" used to be a top-level channel, now a secondary drawer on this
  // page — so this button is no longer mobile-only, since after the
  // downgrade it is the sole entry point to history, and hiding it on
  // desktop would hide the whole surface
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
      // "deposit as project memory" opens the intent composer, and this
      // drawer is a high z-index overlay — without closing it first, the
      // composer would be pinned under the backdrop and unclickable
      onRemember={onRemember && ((candidate) => { setHist(""); onRemember(candidate); })}
    />
  ) : null;
  // switching resolution: business (work item list) vs execution (card
  // board). This changes the granularity of viewing the same work, not the
  // page, so it replaces history rather than pushing a new entry.
  // switching back to the list must also clear the board scope: it only
  // applies to the board, and leaving it would show a "only work item X"
  // banner atop a list that is not actually filtered by it — the UI lying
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

  // two filter rows, shared by both resolutions, always at the top. These
  // used to be swallowed whole by the board's early return, so switching to
  // the board looked like filtering had been removed. Counts require the
  // work-item source, so they do not render when it is unreachable — that
  // is "uncomputable," not "filters removed"
  const filterRows = derived && workitems && workitems.length > 0 ? (
    <>
      <div className="mb-0.5 flex flex-wrap items-center gap-1.5" role="group" aria-label="生命周期">
        {LENSES.filter((item) => PRIMARY_LENSES.has(item.key)).map((item) => {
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
        <details className="relative">
          <summary className="oc-lens cursor-pointer list-none">更多筛选</summary>
          <div className="mt-1 flex flex-wrap gap-1.5 rounded-lg border p-2" style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
            {LENSES.filter((item) => !PRIMARY_LENSES.has(item.key)).map((item) => {
              const count = derived.counts.get(item.key) ?? 0;
              if (item.key === "unknown" && count === 0) return null;
              return (
                <button key={item.key} type="button" className="oc-lens"
                  aria-pressed={lens === item.key} disabled={count === 0}
                  title={item.hint} onClick={() => select(item.key, holder)}>
                  {item.label}<span className="mono" style={{ color: "var(--muted)" }}>{count}</span>
                </button>
              );
            })}
          </div>
        </details>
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

  // the board resolution — one board per WorkItem. Its early returns do
  // not depend on the WorkItem projection being reachable: the business
  // layer being down does not mean the execution layer cannot be viewed,
  // and "what is running or blocked right now" is exactly what most needs
  // to stay visible when the business layer is down
  if (onBoard) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="工作" actions={actions} />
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
        <DomainHeading title="工作" actions={actions} />
        <EmptyState icon={Activity} tone="bad" title="WorkItem 源不可用" hint="未知没有被伪装成空列表。" />
        {drawer}
      </section>
    );
  }
  if (workitems.length === 0 || derived == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="工作" actions={actions} />
        <EmptyState icon={Activity} tone="good" title="当前没有工作项" hint="WorkItem Store 已查询完成。" />
        {drawer}
      </section>
    );
  }

  const { visible, sections } = derived;

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="工作" actions={actions} />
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
                  me={me}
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
            me={me}
            onOpenMessages={onOpenMessages ? () => onOpenMessages(item.id) : undefined}
          />
        ))}</div>
      )}
      {drawer}
    </section>
  );
}

/**
 * There are three reasons for "no graph," meaning different things to a
 * person, and they must not all render as an empty board.
 *
 * The no-graph copy deliberately does not assert a reason: the graph source
 * can mean either an isolated root that never forms a graph, or a
 * per-snapshot cap on how many graphs are sent (with no flag marking that
 * the cap was hit) — the frontend cannot tell which. Hardcoding one would
 * state a guess as fact.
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
 * The board resolution: one board per WorkItem.
 *
 * This revises an earlier decision that assigned the project board to the
 * run page and the subgraph to the detail page, per an explicit founder
 * ruling; do not cite that earlier decision to argue against this one.
 *
 * Deliberately does not repeat the execution-summary count in the board
 * header: that count folds triage/todo into ready on the backend, while the
 * six columns here do not fold them — showing both side by side would
 * produce two numbers that disagree.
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
  // the graph source being wholly unreachable produces one message, not
  // every work item repeating the same complaint
  if (index == null) {
    return (
      <div className="grid gap-5">
        <EmptyState icon={Activity} tone="bad" title="执行图源不可用"
          hint="按工作项切板要靠执行图,这次查不到。下面退回项目板 —— 粒度更粗,但它是真的。" />
        <ProjectBoards boards={boards} onOpenCard={onOpenCard} />
      </div>
    );
  }
  // no join key at all (a partner's root_card stripped server-side, or
  // binding not yet complete) — say plainly that slicing is not possible,
  // and give a coarser but honest answer, rather than N grayed-out "no root
  // card" boxes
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
            these cards genuinely exist on the project board but are not
            enclosed by any WorkItem's subgraph. Slicing by work item would
            make them vanish entirely — silently dropping them displays
            "exists" as "does not." Non-clickability is structural: the
            card-detail endpoint only recognizes cards appearing in some
            subgraph, so clicking would always 404. If even one graph was
            truncated, this list cannot assert "belongs to no work item" —
            a truncated card does have an owner, it just was not projected.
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

/** The project-board fallback: a coarser but certain answer for when
 slicing is not possible. */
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
  // "authoritatively confirmed empty" and "could not be fetched" must be
  // kept distinct — this case has been entirely dropped once already
  // during a rewrite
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
  /** The current user id, used to judge whether a piece of work belongs to
  someone else. */
  me?: string | null;
}) {
  // the precise path: this work item has its own dedicated board, so the
  // board's cards are exactly its cards, and the six columns are the answer
  const exact = exactBoardOf(item, boards);
  // the degraded path: when the board-detail source is unavailable, the
  // root execution subgraph preserves bounded visibility
  const found = exact ? null : lookupWorkItemGraph(item, index);
  return (
    <section className="grid gap-2" aria-label={`工作项看板 ${item.title}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>{item.title}</h2>
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>{item.project.label}</span>
        {/*
          an ownership badge, appearing only when the work is not the
          current user's own. Most work in a shared project is your own, so
          badging everything would be the same as badging nothing; what
          actually needs to stand out at a glance is the few items that
          belong to someone else — you can view but not claim them (the
          action is simply absent from the response, not disabled here).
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
          the two read sources must be distinguishable. Treating a subgraph
          approximation as a complete board would let a person decide based
          on a board that may be missing cards — and it looks identical to
          the precise one unless marked.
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

function WorkItemRow({ item, onOpen, messageCount, onOpenMessages, me }: {
  item: WorkItemProjection;
  onOpen: () => void;
  messageCount: number;
  onOpenMessages?: () => void;
  me?: string | null;
}) {
  const lifecycle = lifecycleLensOf(item);
  const terminal = lifecycle === "done" || lifecycle === "ended";
  const holder = holderOf(item);
  const HolderIcon = holder ? HOLDER_ICON[holder] : null;
  const roles = item.current_roles?.map((role) => role.label).join(", ") || "Role 不可知";
  const progress = item.execution_summary.total == null
    ? "Card 数未知"
    : `${item.execution_summary.done ?? 0}/${item.execution_summary.total} Card 完成`;
  const anchor = item.work_unit ?? item.artifact_index ?? item.root_card;
  const otherOwner = foreignOwner(item, me);
  return (
    <article className="oc-run-row">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="truncate" style={{ color: "var(--ink)" }}>{item.title}</strong>
          {otherOwner && (
            <span className="oc-tag" style={{ color: "var(--muted)", borderColor: "var(--line)" }}
              title={`这是 ${otherOwner} 的工作；你可以查看，但不能修改或验收`}>
              {otherOwner} 的活
            </span>
          )}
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
