import { ArrowLeft, Bot, Boxes, CheckCircle2, CircleHelp, Clock3, ListChecks, UserRound } from "lucide-react";
import type { Ref } from "../../../contract/cockpit";
import { DIRECTION_LABEL, carrierOfHref, type ContextCarrier } from "../../../contract/context";
import type { TaskProjection } from "../../../contract/task";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { WorkItemLabels } from "./WorkItemLabels";
import { WORK_ITEM_ARCHIVE_DIMENSIONS, WORK_ITEM_DECISION_DIMENSIONS } from "../work-item-labels";

const STATE_LABEL: Record<TaskProjection["state"], string> = {
  TASK_STATE_UNSPECIFIED: "未知",
  TASK_STATE_SUBMITTED: "已提交",
  TASK_STATE_WORKING: "进行中",
  TASK_STATE_INPUT_REQUIRED: "等待输入",
  TASK_STATE_AUTH_REQUIRED: "等待授权",
  TASK_STATE_COMPLETED: "已完成",
  TASK_STATE_FAILED: "失败",
  TASK_STATE_CANCELED: "已取消",
  TASK_STATE_REJECTED: "已拒绝",
};

const HOLDER_ICON = {
  human: UserRound,
  agent: Bot,
  external: Clock3,
  none: CheckCircle2,
  unknown: CircleHelp,
};

export function TaskDetail({ task, onBack }: { task: TaskProjection | null; onBack: () => void }) {
  const back = (
    <button type="button" className="oc-btn" onClick={onBack}>
      <ArrowLeft size={14} aria-hidden />
      运行列表
    </button>
  );
  if (!task) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="工作项详情" actions={back} />
        <EmptyState icon={ListChecks} tone="bad" title="这条工作项不在当前投影中" hint="它可能不可见，或工作项源暂不可达。" action={back} />
      </section>
    );
  }

  const HolderIcon = HOLDER_ICON[task.holder];
  const assigned = task.assigned_agent.state === "known" ? task.assigned_agent.ref.label : "未知";
  const coordinator = task.coordinator.state === "known"
    ? task.coordinator.ref.label
    : task.coordinator.state === "none" ? "无（平级）" : "未知";

  return (
    <section className="grid gap-5">
      <DomainHeading title="工作项详情" actions={back} />
      <header className="grid gap-2 border-b pb-4" style={{ borderColor: "var(--line)" }}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="m-0 text-[18px] font-semibold" style={{ color: "var(--ink)" }}>{task.title}</h2>
          <span className="oc-tag"><HolderIcon size={12} aria-hidden />{STATE_LABEL[task.state]}</span>
          {task.substate && <span className="oc-tag mono">{task.substate}</span>}
          {task.legacy && <span className="oc-tag">Legacy</span>}
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span className="mono break-all">A2A Task:{task.id}</span>
          <span>{task.project.label}</span>
          <span>执行:{assigned}</span>
          {task.attempt?.hand && <span>Hand:{task.attempt.hand.label}</span>}
          <span>协调:{coordinator}</span>
          {task.updated_at && <time dateTime={task.updated_at}>{task.updated_at}</time>}
        </div>
        {/*
          两组分开摆:上一行是"该不该现在动它"(决策),下一行是"它是什么、从哪来"(归档)。
          推成一排时七个芯片权重相同,人就得自己每次重新分类 —— 那正是应该由界面承担的成本。
        */}
        <WorkItemLabels
          labels={task.labels}
          only={WORK_ITEM_DECISION_DIMENSIONS}
          ariaLabel="工作项决策维度"
        />
        <WorkItemLabels
          labels={task.labels}
          only={WORK_ITEM_ARCHIVE_DIMENSIONS}
          withTags
          ariaLabel="工作项归档维度"
        />
      </header>

      <section className="grid gap-2" aria-label="工作项目标">
        <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>目标</h3>
        <p className="m-0 text-sm leading-6" style={{ color: "var(--ink)" }}>{task.objective || "源未提供 objective"}</p>
      </section>

      {task.next_action && (
        <section className="grid gap-2 border-y py-3" aria-label="工作项下一步" style={{ borderColor: "var(--line)" }}>
          <span className="oc-eyebrow">下一步 · {task.next_action.actor}</span>
          <strong style={{ color: "var(--ink)" }}>{task.next_action.label}</strong>
          <p className="m-0 text-xs leading-5" style={{ color: "var(--muted)" }}>{task.next_action.guide}</p>
          {task.next_action.surface && <RefLink refItem={task.next_action.surface} />}
        </section>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        <StringList title="成功判据" values={task.success} />
        <StringList title="约束" values={task.constraints} />
      </div>

      <ArtifactsAndEvidence task={task} />
      {task.attempt && <AttemptDetail task={task} />}
      <ExecutionDetail task={task} />
    </section>
  );
}

/**
 * 产物与证据 —— 按**上下文承载**就地标注(ADR 0080)。
 *
 * 承载是每条 ref 的 **facet**,不是第三个桶:单开一段「上下文」会把同一批链接再列一遍
 * (实测 100% 重复)。故就地分组标注:归得到承载的带“承载·方向”眉标,
 * 归不到的(`agent://` / `infra://` 等控制面引用)保持原样平铺 —— **不猜、不兜底**。
 * 数据全部来自既有 `artifacts` / `evidence`,未新增后端字段。
 */
function ArtifactsAndEvidence({ task }: { task: TaskProjection }) {
  const grouped = new Map<string, { carrier: ContextCarrier; refs: Ref[] }>();
  const plain: Ref[] = [];
  for (const item of [...(task.artifacts ?? []), ...task.evidence]) {
    const carrier = carrierOfHref(item.href);
    if (!carrier) {
      plain.push(item);
      continue;
    }
    const bucket = grouped.get(carrier.carrier) ?? { carrier, refs: [] };
    bucket.refs.push(item);
    grouped.set(carrier.carrier, bucket);
  }
  const sourceMissing = task.artifacts == null && task.evidence.length === 0;
  const empty = task.artifacts?.length === 0 && task.evidence.length === 0;
  return (
    <section className="grid gap-2" aria-label="工作项产物与证据">
      <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>产物与证据</h3>
      {[...grouped.values()].map(({ carrier, refs }) => (
        <div key={carrier.carrier} className="grid gap-1">
          <span className="oc-eyebrow">{carrier.title} · {DIRECTION_LABEL[carrier.direction]}</span>
          <div className="flex flex-wrap gap-2">
            {refs.map((item) => <RefLink key={`${carrier.carrier}:${item.href}`} refItem={item} />)}
          </div>
        </div>
      ))}
      {(plain.length > 0 || sourceMissing || empty) && (
        <div className="flex flex-wrap gap-2">
          {plain.map((item) => <RefLink key={`plain:${item.href}`} refItem={item} />)}
          {sourceMissing && <span className="text-xs" style={{ color: "var(--muted)" }}>源未提供</span>}
          {empty && <span className="text-xs" style={{ color: "var(--muted)" }}>暂无</span>}
        </div>
      )}
    </section>
  );
}

function AttemptDetail({ task }: { task: TaskProjection }) {  const attempt = task.attempt!;
  return (
    <section className="grid gap-2 border-t pt-3" aria-label="执行尝试" style={{ borderColor: "var(--line)" }}>
      <div className="flex flex-wrap items-center gap-2">
        <Clock3 size={14} aria-hidden />
        <span className="oc-eyebrow">Attempt · {attempt.state === "active" ? "执行中" : "已结束"}</span>
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{attempt.id}</span>
      </div>
      <div className="flex flex-wrap gap-2">
        <RefLink refItem={attempt.executor} />
        {attempt.hand && <RefLink refItem={attempt.hand} />}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs" style={{ color: "var(--muted)" }}>
        {attempt.started_at && <span>开始:{attempt.started_at}</span>}
        {attempt.heartbeat_at && <span>心跳:{attempt.heartbeat_at}</span>}
        {attempt.ended_at && <span>结束:{attempt.ended_at}</span>}
        {attempt.outcome && <span>结果:{attempt.outcome}</span>}
      </div>
    </section>
  );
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

function ExecutionDetail({ task }: { task: TaskProjection }) {
  if (task.execution.kind === "direct") {
    return <section className="flex items-center gap-2 border-t pt-3" aria-label="执行方式" style={{ borderColor: "var(--line)" }}><Bot size={14} aria-hidden /><span className="text-xs" style={{ color: "var(--muted)" }}>直接执行 · 无 backend</span></section>;
  }
  if (task.execution.kind === "unknown") {
    return <section className="flex items-center gap-2 border-t pt-3" aria-label="执行方式" style={{ borderColor: "var(--line)" }}><CircleHelp size={14} aria-hidden /><span className="text-xs" style={{ color: "var(--muted)" }}>执行方式未知</span></section>;
  }
  return (
    <details className="border-t pt-3" style={{ borderColor: "var(--line)" }}>
      <summary className="flex cursor-pointer list-none items-center gap-2 text-xs" style={{ color: "var(--muted)" }}>
        <Boxes size={14} aria-hidden />
        {task.execution.backend.href === "infra://hermes-kanban" ? "Hermes 执行细节" : "Backend 执行细节"}
      </summary>
      <div className="mt-3 flex flex-wrap gap-2">
        <RefLink refItem={task.execution.backend} />
        {task.execution.surface && <RefLink refItem={task.execution.surface} />}
        {task.execution.nativeEvidence.map((item) => <RefLink key={item.href} refItem={item} />)}
      </div>
    </details>
  );
}