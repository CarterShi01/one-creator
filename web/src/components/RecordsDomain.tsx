import { BookMarked, CircleAlert, FilePenLine, History, ListChecks, MessageSquareText, Play } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { RecordProjection } from "../../../contract/receipt";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";

const TYPE: Record<RecordProjection["type"], { label: string; Icon: LucideIcon }> = {
  answer: { label: "回答", Icon: MessageSquareText },
  change: { label: "变更", Icon: FilePenLine },
  run: { label: "运行", Icon: Play },
  task: { label: "任务", Icon: ListChecks },
  workitem: { label: "工作项", Icon: BookMarked },
};

const OUTCOME: Record<RecordProjection["outcome"], string> = {
  answered: "已回答",
  degraded: "降级回答",
  applied: "已应用",
  staged: "已落卡",
  completed: "已完成",
  accepted: "已验收",
  failed: "失败",
  canceled: "已取消",
  rejected: "已拒绝",
};

function localTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "时间未知"
    : date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });
}

export interface MemoryCandidate {
  project: string;
  sourceRef: string;
  title: string;
}

function memoryCandidate(record: RecordProjection): MemoryCandidate | null {
  const acceptedWorkItem = record.type === "workitem" && record.outcome === "accepted";
  const completedExecution = ["task", "run"].includes(record.type) && record.outcome === "completed";
  if (!acceptedWorkItem && !completedExecution) return null;
  const task = record.targets.find((ref) => ref.href.startsWith("task://"));
  const workitem = record.targets.find((ref) => ref.href.startsWith("workitem://"));
  if (record.type === "run" && task) return null;
  const target = record.targets.find((ref) => ref.href.startsWith("project://"));
  const project = target?.href.slice("project://".length) ?? "";
  if (!/^[a-z0-9][a-z0-9-]{0,63}$/.test(project)) return null;
  const subject = workitem?.href.split("/").at(-1) || task?.href.slice("task://".length) || record.receipt_id;
  return {
    project,
    sourceRef: `records://${record.receipt_id}`,
    title: `${record.type === "workitem" ? "WorkItem" : record.type === "task" ? "Task" : "Run"} ${subject} 复盘`,
  };
}

export function RecordsDomain({
  records,
  onRemember,
}: {
  records: RecordProjection[] | null;
  onRemember?: (candidate: MemoryCandidate) => void;
}) {
  if (records == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="记录" />
        <EmptyState
          icon={CircleAlert}
          tone="bad"
          title="记录源不可用或私域尚未升级"
          hint="这里不会拿浏览器历史或空数组冒充审计事实。"
        />
      </section>
    );
  }

  if (records.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="记录" />
        <EmptyState
          icon={History}
          tone="good"
          title="权威索引目前为空"
          hint="Records 源已查询成功；后续回答、变更与 Run 回执会出现在这里。"
        />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="记录" />
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
        这里只存发生了什么与证据在哪。WorkItem Artifact、回答、Card result 与记忆正文仍留在原真相源。
      </p>
      <section className="grid gap-2" aria-label="回执历史">
        {records.map((record) => {
          const { Icon, label } = TYPE[record.type];
          const candidate = memoryCandidate(record);
          return (
            <article key={record.receipt_id} className="oc-run-row oc-record-row" data-record-type={record.type}>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Icon size={14} aria-hidden style={{ color: "var(--muted)" }} />
                  <strong style={{ color: "var(--ink)" }}>{label}</strong>
                  <span className="oc-tag">{OUTCOME[record.outcome]}</span>
                  <time className="mono text-[11px]" dateTime={record.at} style={{ color: "var(--muted)" }}>
                    {localTime(record.at)}
                  </time>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
                  <span className="mono">{record.receipt_id}</span>
                  <span>{record.actor}</span>
                </div>
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                {record.targets.map((ref) => <RefLink key={`target:${ref.href}`} refItem={ref} />)}
                {record.evidence.map((ref) => <RefLink key={`evidence:${ref.href}`} refItem={ref} />)}
                {record.memory && <RefLink refItem={record.memory} />}
                {candidate && onRemember && (
                  <button type="button" className="oc-btn" onClick={() => onRemember(candidate)}>
                    <BookMarked size={13} aria-hidden />
                    沉淀为项目记忆
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </section>
    </section>
  );
}
