import { useState } from "react";
import { ArrowLeft, GitBranch, LayoutGrid, ListChecks } from "lucide-react";
import type { Ref } from "../../../contract/cockpit";
import type { CardGraph } from "../../../contract/board";
import type { WorkItemProjection } from "../../../contract/work-item";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { WorkItemLabels } from "./WorkItemLabels";
import { CardGraphView } from "./CardGraphView";
import { WORK_ITEM_ARCHIVE_DIMENSIONS, WORK_ITEM_DECISION_DIMENSIONS } from "../work-item-labels";
import { BoardCardDrawer } from "./BoardCardDrawer";
import { graphFor } from "../board-scope";

const BUSINESS_LABEL: Record<WorkItemProjection["business_status"], string> = {
  active: "业务进行中",
  accepted: "已整体验收",
  canceled: "已取消",
};

const EXECUTION_LABEL: Record<WorkItemProjection["execution_state"], string> = {
  pending: "Root 绑定中",
  ready: "待启动",
  running: "执行中",
  blocked: "执行阻塞",
  "awaiting-acceptance": "待整体验收",
  completed: "执行完成",
  canceled: "执行取消",
  unknown: "执行未知",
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

export function WorkItemDetail({ item, graphs, onBack, canWrite, onChanged, onOpenBoard }: {
  item: WorkItemProjection | null;
  graphs?: CardGraph[] | null;
  onBack: () => void;
  canWrite: boolean;
  onChanged: () => void;
  /** Drills down into this work item's own board. */
  onOpenBoard?: (workitemId: string) => void;
}) {
  const [selectedCard, setSelectedCard] = useState<string | null>(null);
  const back = (
    <button type="button" className="oc-btn" onClick={onBack}>
      <ArrowLeft size={14} aria-hidden />任务列表
    </button>
  );
  if (!item) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="工作项详情" actions={back} />
        <EmptyState icon={ListChecks} tone="bad" title="这条工作项不在当前投影中" hint="它可能不可见，或 WorkItem Store 暂不可达。" action={back} />
      </section>
    );
  }

  const graph = graphFor(item, graphs);
  const roles = item.current_roles?.map((role) => role.label).join("、") || "不可知";
  const hands = item.current_hands == null ? "不可知" : item.current_hands.map((hand) => hand.label).join("、") || "无";
  const summary = item.execution_summary;

  return (
    <section className="grid gap-5">
      <DomainHeading title="工作项详情" actions={back} />
      <header className="grid gap-2 border-b pb-4" style={{ borderColor: "var(--line)" }}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="m-0 text-[18px] font-semibold" style={{ color: "var(--ink)" }}>{item.title}</h2>
          <span className="oc-tag">{BUSINESS_LABEL[item.business_status]}</span>
          <span className="oc-tag">{EXECUTION_LABEL[item.execution_state]}</span>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span className="mono break-all">WorkItem:{item.id}</span><span>{item.project.label}</span>
          <span>当前 Role:{roles}</span><span>当前 Hand:{hands}</span>
          <span>协调:{item.coordinator_role?.label ?? "无"}</span>
          {item.updated_at && <time dateTime={item.updated_at}>{item.updated_at}</time>}
        </div>
        <WorkItemLabels labels={item.labels} only={WORK_ITEM_DECISION_DIMENSIONS} ariaLabel="工作项决策维度" />
        <WorkItemLabels labels={item.labels} only={WORK_ITEM_ARCHIVE_DIMENSIONS} withTags ariaLabel="工作项归档维度" />
      </header>

      <section className="grid gap-2" aria-label="工作项目标">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>目标</h3>
        <p className="m-0 text-sm leading-6" style={{ color: "var(--ink)" }}>{item.objective || "源未提供 objective"}</p>
      </section>

      <section className="grid gap-2" aria-label="执行摘要">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行摘要</h3>
        <div className="flex flex-wrap gap-2">
          <Count label="全部" value={summary.total} /><Count label="完成" value={summary.done} />
          <Count label="运行" value={summary.running} /><Count label="阻塞" value={summary.blocked} />
          <Count label="待启动" value={summary.ready} />
          {!summary.complete && <span className="oc-tag" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}>计数不完整</span>}
        </div>
        {item.exceptions.map((entry) => (
          <p key={entry.kind} className="m-0 text-xs" style={{ color: "var(--warn)" }}>{exceptionLabel(entry)}</p>
        ))}
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        <StringList title="成功判据" values={item.success} />
        <StringList title="约束" values={item.constraints} />
      </div>

      <section className="grid gap-2" aria-label="Context 与正式产物">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>Context 与正式产物</h3>
        <div className="flex flex-wrap gap-2">
          {item.work_unit && <RefLink refItem={item.work_unit} />}
          {item.artifact_index && <RefLink refItem={item.artifact_index} />}
          {!item.work_unit && !item.artifact_index && <span className="text-xs" style={{ color: "var(--muted)" }}>暂无</span>}
        </div>
      </section>

      <PolicyRefs item={item} />

      <section className="grid gap-2 border-t pt-3" aria-label="Card 执行边界" style={{ borderColor: "var(--line)" }}>
        <div className="flex items-center gap-2"><GitBranch size={14} aria-hidden /><h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>Card 执行</h3></div>
        <p className="m-0 text-xs leading-5" style={{ color: "var(--muted)" }}>细粒度 Card 与 DAG 由 Work Unit 内的 Backlog 管理；claim、Run 与待人项由 Brain 定序。</p>
        <div className="flex flex-wrap gap-2">
          {/*
            an in-page drill-down entry point. Not rendered when the root
            card is null — that means binding isn't complete yet (or the
            current identity can't see this field), and clicking through
            would land on an empty board that reads as "this work has no
            cards." Fail-soft: one fewer button rather than a false answer.
          */}
          {onOpenBoard && item.root_card && (
            <button type="button" className="oc-btn" onClick={() => onOpenBoard(item.id)}
              title="在看板中查看这个工作项的卡">
              <LayoutGrid size={13} aria-hidden />在看板中查看
            </button>
          )}
          {item.execution_surface && <RefLink refItem={item.execution_surface} />}{item.root_card && <RefLink refItem={item.root_card} />}
        </div>
      </section>

      {graph && (
        <section className="grid gap-2" aria-label="执行子图">
          <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行子图</h3>
          <CardGraphView graph={graph} onOpenCard={(card) => setSelectedCard(card.id)} />
        </section>
      )}
      {selectedCard && graph && (
        <BoardCardDrawer
          board={graph.board}
          cardId={selectedCard}
          canWrite={canWrite}
          onClose={() => setSelectedCard(null)}
          onChanged={onChanged}
        />
      )}
    </section>
  );
}

function Count({ label, value }: { label: string; value: number | null }) {
  return <span className="oc-tag">{label} <span className="mono">{value ?? "—"}</span></span>;
}

function StringList({ title, values }: { title: string; values: string[] | null }) {
  return (
    <section className="grid gap-2" aria-label={title}>
      <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>{title}</h3>
      {values == null && <span className="text-xs" style={{ color: "var(--muted)" }}>源未提供</span>}
      {values?.length === 0 && <span className="text-xs" style={{ color: "var(--muted)" }}>无</span>}
      {values && values.length > 0 && <ul className="m-0 grid gap-1.5 pl-5 text-sm" style={{ color: "var(--ink)" }}>{values.map((value) => <li key={value}>{value}</li>)}</ul>}
    </section>
  );
}

function RefGroup({ label, values }: { label: string; values: Ref[] | null }) {
  if (values == null) return null;
  return (
    <div className="grid gap-1">
      <span className="oc-eyebrow">{label}</span>
      <div className="flex flex-wrap gap-2">
        {values.length ? values.map((value) => <RefLink key={value.href} refItem={value} />) : <span className="text-xs" style={{ color: "var(--muted)" }}>无</span>}
      </div>
    </div>
  );
}

function PolicyRefs({ item }: { item: WorkItemProjection }) {
  return (
    <section className="grid gap-2" aria-label="执行约束">
      <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>执行约束</h3>
      <RefGroup label="必需 Role" values={item.required_roles} />
      <RefGroup label="允许 Role" values={item.allowed_roles} />
      <RefGroup label="优先 Hand" values={item.preferred_hands} />
      <RefGroup label="允许 Hand" values={item.allowed_hands} />
      {item.workflow && <RefLink refItem={item.workflow} />}
    </section>
  );
}
