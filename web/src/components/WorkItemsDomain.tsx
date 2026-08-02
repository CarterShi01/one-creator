import {
  Activity, ChevronRight, CircleDot, History, LayoutGrid, ListTree, Mail, Plus, UserRound, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { WorkItemProjection } from "../../../contract/work-item";
import type { BoardColumnCard, BoardProjection } from "../../../contract/board";
import type { RecordProjection } from "../../../contract/receipt";
import { BoardView } from "./BoardView";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { RecordsDrawer, type MemoryCandidate, type RecordProjectOption } from "./RecordsDrawer";
import { workItemKey } from "../workitem-key";
import { WorkItemLabels } from "./WorkItemLabels";
import { byWorkItemPriority, workItemLabel, workItemPriority, WORK_ITEM_ROW_DIMENSIONS } from "../work-item-labels";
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
  { key: "working", label: "进行中", hint: "Hermes root graph 正在推进" },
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
    case "graph-unavailable": return "Hermes 执行图不可用";
    case "blocked-cards": return `${item.count} 张 Card 阻塞`;
    case "graph-truncated": return "执行计数不完整";
    case "unknown-card-status": return `${item.count} 张 Card 状态未知`;
  }
}

const OPEN_SECTIONS: LifecycleFilter[] = ["blocked", "working", "queued", "unknown"];

export function WorkItemsDomain({
  workitems,
  boards,
  onOpenBoardCard,
  onOpenWorkItem,
  records,
  recordProjects,
  onRemember,
  onCreate,
  messageCounts,
  onOpenMessages,
}: {
  workitems: WorkItemProjection[] | null;
  /** 六列看板(Card 层)。`null` = 源不可达;`undefined` = 本次不提供看板镜头。 */
  boards?: BoardProjection[] | null;
  onOpenBoardCard?: (card: BoardColumnCard) => void;
  onOpenWorkItem: (item: WorkItemProjection) => void;
  /** 回执历史。`null` = 源不可达 —— 与「没有回执」是两回事,抽屉里分开报。 */
  records?: RecordProjection[] | null;
  recordProjects?: RecordProjectOption[];
  onRemember?: (candidate: MemoryCandidate) => void;
  onCreate?: () => void;
  messageCounts?: Map<string, number>;
  onOpenMessages?: (workitemId: string) => void;
}) {
  const [stateRaw] = useParam("st");
  const [holderRaw] = useParam("hold");
  const [viewRaw, setView] = useParam("bv");
  const [histRaw, setHist] = useParam("hist");
  const [projRaw, setProj] = useParam("proj");
  const patch = useParamBatch();
  const lens: LifecycleLens = isLifecycleFilter(stateRaw) ? stateRaw : "open";
  const holder: WorkItemHolder | null = isHolderFilter(holderRaw) ? holderRaw : null;
  // 看板镜头只在 boards 真的传进来时才存在 —— 没有数据就不该有那个按钮。
  const boardable = boards !== undefined;
  const onBoard = boardable && viewRaw === "board";
  // 历史是**二级面**:只在被打开时才存在。`records === undefined` = 本次不提供历史镜头。
  const historyable = records !== undefined;
  const onHistory = historyable && histRaw === "1";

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
  const viewAction = boardable ? (
    <div className="oc-segments" role="group" aria-label="分辨率">
      <button
        type="button"
        className={`oc-btn${onBoard ? "" : " active"}`}
        aria-pressed={!onBoard}
        onClick={() => setView("")}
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

  // ── 看板镜头:Card 层,与下面的 WorkItem 列表是同一批活的两个分辨率 ──────────
  if (onBoard) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="任务" actions={actions} />
        {boards === null ? (
          <EmptyState
            icon={Activity}
            tone="bad"
            title="看板源不可用"
            hint="这不是「板上没有卡」—— 是这次查不到。未知没有被伪装成空板。"
          />
        ) : boards.length === 0 ? (
          <EmptyState icon={Activity} tone="good" title="没有看板" hint="权威确认为空。" />
        ) : (
          boards.map((board) => (
            <section key={board.board} className="grid gap-2" aria-label={`板 ${board.board}`}>
              <h3 className="m-0 text-[12px] font-semibold mono" style={{ color: "var(--ink-dim)" }}>
                {board.board}
              </h3>
              <BoardView board={board} onOpenCard={onOpenBoardCard} />
            </section>
          ))
        )}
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
  if (workitems.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="任务" actions={actions} />
        <EmptyState icon={Activity} tone="good" title="当前没有工作项" hint="WorkItem Store 已查询完成。" />
        {drawer}
      </section>
    );
  }

  const select = (nextLens: LifecycleLens, nextHolder: WorkItemHolder | null): void => {
    patch({ st: nextLens === "open" ? null : nextLens, hold: nextHolder }, { replace: true });
  };
  const byLens = workitems.filter((item) => matchesLifecycleLens(item, lens));
  const visible = byWorkItemPriority(
    holder == null ? byLens : byLens.filter((item) => holderOf(item) === holder),
    (item) => item.labels,
  );
  const holderRowVisible = lens !== "done" && lens !== "ended";
  const sections = lens === "open"
    ? OPEN_SECTIONS
      .map((key) => ({ key, items: visible.filter((item) => lifecycleLensOf(item) === key) }))
      .filter((section) => section.items.length > 0)
    : [];

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="任务" actions={actions} />
      <div className="mb-0.5 flex flex-wrap items-center gap-1.5" role="group" aria-label="生命周期">
        {LENSES.map((item) => {
          const count = workitems.filter((candidate) => matchesLifecycleLens(candidate, item.key)).length;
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
            const count = byLens.filter((item) => holderOf(item) === candidate).length;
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