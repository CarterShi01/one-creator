import { useState } from "react";
import { ArrowLeft, CircleDot, Clock3, GitBranch, UserRound } from "lucide-react";
import type { RunProjection } from "../../../contract/run";
import type { CardGraph } from "../../../contract/board";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { CardGraphView } from "./CardGraphView";
import { BoardCardDrawer } from "./BoardCardDrawer";

const STATE_LABEL: Record<RunProjection["state"], string> = {
  needs_human: "等我",
  running: "系统推进",
  waiting_external: "等待外部手",
  stalled: "失速",
  completed: "已完成",
  failed: "失败",
  canceled: "已取消",
  unknown: "未知",
};

const HOLDER_ICON = { human: UserRound, system: CircleDot, external: Clock3, none: CircleDot, unknown: CircleDot };

export function RunDetail({
  run,
  runs,
  graphs,
  onBack,
  onOpenRun,
  canWrite,
  onChanged,
}: {
  run: RunProjection | null;
  runs: RunProjection[] | null;
  /** null means the graph source is unreachable (not rendered); [] means
  confirmed no graphs. Both render the same here, but the semantics differ. */
  graphs?: CardGraph[] | null;
  onBack: () => void;
  onOpenRun: (run: RunProjection) => void;
  canWrite: boolean;
  onChanged: () => void;
}) {
  const [selectedCard, setSelectedCard] = useState<string | null>(null);
  const back = (
    <button type="button" className="oc-btn" onClick={onBack}>
      <ArrowLeft size={14} aria-hidden />
      任务列表
    </button>
  );
  if (!run) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行详情" actions={back} />
        <EmptyState
          icon={GitBranch}
          tone="bad"
          title="这条运行不在当前活跃投影中"
          hint="它可能已经结束、被取消，或私域源暂不可达；这里不会用旧会话补出状态。"
          action={back}
        />
      </section>
    );
  }

  const sameBoard = (runs ?? []).filter((item) => item.source.board === run.source.board);
  const byCard = new Map(sameBoard.map((item) => [item.source.card_id, item]));
  const HolderIcon = HOLDER_ICON[run.holder];
  const control = {
    label: "MCP 控制面",
    href: `brain-mcp://kanban?board=${encodeURIComponent(run.source.board ?? "")}&card=${run.source.card_id}`,
  };

  // finds the graph containing this card by an exact card_id match; not
  // found means not rendered, fail-soft. Never guessed or fuzzy-matched —
  // drawing the wrong graph is far worse than drawing none
  const cardKey = String(run.source.card_id);
  const graph = (graphs ?? []).find(
    (candidate) => candidate.board === run.source.board && candidate.cards.some((card) => card.id === cardKey),
  ) ?? null;

  return (
    <section className="grid gap-5">
      <DomainHeading title="运行详情" actions={back} />

      <header className="grid gap-2 border-b pb-4" style={{ borderColor: "var(--line)" }}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="m-0 text-[18px] font-semibold" style={{ color: "var(--ink)" }}>{run.title}</h2>
          <span className="oc-tag"><HolderIcon size={12} aria-hidden />{STATE_LABEL[run.state]}</span>
          {run.assignee && <span className="oc-tag">@{run.assignee}</span>}
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span className="mono">{run.source.board}</span>
          <span className="mono">card {run.source.card_id}</span>
          <span className="mono">run {run.source.run_id ?? "—"}</span>
          <span>完成判据:源未提供</span>
        </div>
      </header>

      <section className="grid gap-2" aria-label="运行路径">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>依赖路径</h3>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
          <NeighborColumn label="前置" ids={run.depends_on} board={run.source.board} byCard={byCard} onOpenRun={onOpenRun} />
          <div className="min-w-0 border-y px-3 py-3 md:border-x md:border-y-0" style={{ borderColor: "var(--line2)", background: "var(--accent-ghost)" }}>
            <span className="oc-eyebrow">当前</span>
            <strong className="mt-1 block truncate" style={{ color: "var(--ink)" }}>{run.title}</strong>
            <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>#{run.source.card_id}</span>
          </div>
          <NeighborColumn label="下一步" ids={run.unlocks} board={run.source.board} byCard={byCard} onOpenRun={onOpenRun} />
        </div>
      </section>

      {graph && (
        <section className="grid gap-2" aria-label="执行子图">
          <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行子图</h3>
          <CardGraphView graph={graph} onOpenCard={(card) => setSelectedCard(card.id)} />
        </section>
      )}

      <section className="grid gap-2" aria-label="运行事件">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>最近真实事件</h3>
        {run.last_event ? (
          <div className="flex flex-wrap items-center gap-3 border-y py-3" style={{ borderColor: "var(--line)" }}>
            <time className="mono text-[11px]" dateTime={run.last_event.at ?? undefined} style={{ color: "var(--muted)" }}>
              {run.last_event.at ?? "时间未知"}
            </time>
            <strong style={{ color: "var(--ink)" }}>{run.last_event.summary}</strong>
            {run.last_event.evidence && <RefLink refItem={run.last_event.evidence} />}
          </div>
        ) : (
          <EmptyState title="还没有可投影的真实事件" hint="未知不是零进展；等待 Hermes 写入 event 后再显示。" />
        )}
      </section>

      <section className="flex flex-wrap items-center gap-2" aria-label="运行证据与控制">
        {run.evidence.map((item) => <RefLink key={item.href} refItem={item} />)}
        <RefLink refItem={control} />
      </section>

      {selectedCard && run.source.board && (
        <BoardCardDrawer
          board={run.source.board}
          cardId={selectedCard}
          canWrite={canWrite}
          onClose={() => setSelectedCard(null)}
          onChanged={onChanged}
        />
      )}
    </section>
  );
}

function NeighborColumn({
  label,
  ids,
  board,
  byCard,
  onOpenRun,
}: {
  label: string;
  ids: Array<number | string>;
  board?: string;
  byCard: Map<number | string, RunProjection>;
  onOpenRun: (run: RunProjection) => void;
}) {
  return (
    <div className="min-w-0 px-3 py-3">
      <span className="oc-eyebrow">{label}</span>
      <div className="mt-1 grid gap-1.5">
        {ids.length === 0 && <span className="text-[11px]" style={{ color: "var(--muted)" }}>无</span>}
        {ids.map((id) => {
          const neighbor = byCard.get(id);
          return neighbor ? (
            <button key={id} type="button" className="oc-btn w-fit max-w-full" onClick={() => onOpenRun(neighbor)}>
              <span className="truncate">#{id} {neighbor.title}</span>
            </button>
          ) : (
            <RefLink key={id} refItem={{ label: `kanban://${board}/${id}`, href: `kanban://${board}/${id}` }} />
          );
        })}
      </div>
    </div>
  );
}
