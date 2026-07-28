import { Activity, Bot, CheckCircle2, ChevronRight, CircleHelp, Clock3, History, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { TaskProjection } from "../../../contract/task";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { taskKey } from "../task-key";
import { WorkItemLabels } from "./WorkItemLabels";

const GROUPS: { key: TaskProjection["holder"]; label: string; Icon: LucideIcon }[] = [
  { key: "human", label: "等我", Icon: UserRound },
  { key: "agent", label: "Agent 推进", Icon: Bot },
  { key: "external", label: "等待外部", Icon: Clock3 },
  { key: "unknown", label: "归因未知", Icon: CircleHelp },
  { key: "none", label: "已收束", Icon: CheckCircle2 },
];

const STATE_LABEL: Record<TaskProjection["state"], string> = {
  TASK_STATE_UNSPECIFIED: "未知",
  TASK_STATE_SUBMITTED: "已提交",
  TASK_STATE_WORKING: "进行中",
  TASK_STATE_INPUT_REQUIRED: "等输入",
  TASK_STATE_AUTH_REQUIRED: "等授权",
  TASK_STATE_COMPLETED: "已完成",
  TASK_STATE_FAILED: "失败",
  TASK_STATE_CANCELED: "已取消",
  TASK_STATE_REJECTED: "已拒绝",
};

export function TasksDomain({
  tasks,
  onOpenTask,
  onOpenRecords,
}: {
  tasks: TaskProjection[] | null;
  onOpenTask: (task: TaskProjection) => void;
  onOpenRecords?: () => void;
}) {
  const recordsAction = onOpenRecords ? (
    <button type="button" className="oc-btn oc-mobile-only" onClick={onOpenRecords}>
      <History size={13} aria-hidden />
      历史记录
    </button>
  ) : undefined;

  if (tasks == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行" actions={recordsAction} />
        <EmptyState icon={Activity} tone="bad" title="工作项源不可用" hint="系统没有把未知伪装成空列表。" />
      </section>
    );
  }

  if (tasks.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行" actions={recordsAction} />
        <EmptyState icon={Activity} tone="good" title="当前没有工作项" hint="Brain 工作项 authority 已查询完成。" />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="运行" actions={recordsAction} />
      <div className="grid gap-5">
        {GROUPS.map((group) => {
          const items = tasks.filter((task) => task.holder === group.key);
          if (!items.length) return null;
          return (
            <section key={group.key} className="grid gap-2" aria-label={group.label}>
              <div className="flex items-center gap-2">
                <group.Icon size={14} aria-hidden style={{ color: group.key === "human" ? "var(--warn)" : "var(--muted)" }} />
                <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>{group.label}</h2>
                <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{items.length}</span>
              </div>
              <div className="grid gap-2">
                {items.map((task) => (
                  <TaskRow key={taskKey(task)} task={task} onOpen={() => onOpenTask(task)} />
                ))}
              </div>
            </section>
          );
        })}
      </div>
    </section>
  );
}

function TaskRow({ task, onOpen }: { task: TaskProjection; onOpen: () => void }) {
  const assigned = task.assigned_agent.state === "known" ? task.assigned_agent.ref.label : "未解析";
  return (
    <article className="oc-run-row">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="truncate" style={{ color: "var(--ink)" }}>{task.title}</strong>
          <span className="oc-tag">{STATE_LABEL[task.state]}</span>
          {task.substate && <span className="oc-tag mono">{task.substate}</span>}
          {task.legacy && <span className="oc-tag">Legacy</span>}
          <WorkItemLabels labels={task.labels} compact limit={3} />
        </div>
        <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span>{task.project.label}</span>
          <span>@{assigned}</span>
          {task.next_action && <span>下一步:{task.next_action.label}</span>}
          {task.updated_at && <time dateTime={task.updated_at}>{task.updated_at}</time>}
        </div>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {task.evidence[0] && <RefLink refItem={task.evidence[0]} />}
        <button type="button" className="oc-icon-btn" onClick={onOpen} aria-label={`查看工作项详情:${task.title}`} title="查看工作项详情">
          <ChevronRight size={15} aria-hidden />
        </button>
      </div>
    </article>
  );
}