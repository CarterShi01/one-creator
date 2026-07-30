import { Activity, ChevronRight, CircleDot, Clock3, History, Plus, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { RunProjection } from "../../../contract/run";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { runKey } from "../run-key";

const GROUPS: {
  key: "human" | "system" | "external" | "unknown";
  label: string;
  Icon: LucideIcon;
  hint: string;
}[] = [
  { key: "human", label: "等我", Icon: UserRound, hint: "缺信息、依赖或方向选择" },
  { key: "system", label: "系统推进", Icon: CircleDot, hint: "Hermes 正在执行或等待调度" },
  { key: "external", label: "等待外部手", Icon: Clock3, hint: "外部 hand 持有本次 run" },
  { key: "unknown", label: "归因未知", Icon: Activity, hint: "源数据不足,不猜持球者" },
];

const STATUS_LABEL: Record<RunProjection["native_status"], string> = {
  running: "运行中",
  ready: "待调度",
  blocked: "阻塞",
  unknown: "未知",
};

export function RunsDomain({
  runs,
  onOpenRun,
  onOpenRecords,
  onCreate,
  legacyFallback = false,
}: {
  runs: RunProjection[] | null;
  onOpenRun: (run: RunProjection) => void;
  onOpenRecords?: () => void;
  onCreate?: () => void;
  legacyFallback?: boolean;
}) {
  const recordsAction = onOpenRecords ? (
    <button type="button" className="oc-btn oc-mobile-only" onClick={onOpenRecords}>
      <History size={13} aria-hidden />
      历史记录
    </button>
  ) : undefined;
  // 创建走 Brain 工作项 authority,与这里显示的是 Task 还是 legacy Run 无关 ——
  // 投影降级不该把写入口一并拿掉。
  const createAction = onCreate ? (
    <button type="button" className="oc-btn action-primary" onClick={onCreate}>
      <Plus size={13} aria-hidden />
      新建工作项
    </button>
  ) : undefined;
  const headingActions = (
    <div className="flex items-center gap-2">
      {legacyFallback && <span className="oc-tag">兼容视图</span>}
      {recordsAction}
      {createAction}
    </div>
  );
  if (runs == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行" actions={headingActions} />
        <EmptyState
          icon={Activity}
          tone="bad"
          title="运行源不可用或私域尚未升级"
          hint="这里不会拿空列表冒充没有运行。等 Hermes Runs metadata 投影可达后再显示。"
        />
      </section>
    );
  }

  if (runs.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行" actions={headingActions} />
        <EmptyState icon={Activity} tone="good" title="当前没有活跃运行" hint="Hermes 已查询完成,ready / running / blocked 均为空。" />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="运行" actions={headingActions} />
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
        {legacyFallback ? "工作项源暂不可用，当前显示 Hermes 运行投影。" : "只读 Hermes card / run / event。"}
      </p>
      <div className="grid gap-5">
        {GROUPS.map((group) => {
          const items = runs.filter((run) => run.holder === group.key);
          if (!items.length) return null;
          return (
            <section key={group.key} className="grid gap-2" aria-label={group.label}>
              <div className="flex items-center gap-2">
                <group.Icon size={14} aria-hidden style={{ color: group.key === "human" ? "var(--warn)" : "var(--muted)" }} />
                <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>{group.label}</h2>
                <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{items.length}</span>
                <span className="text-[11px]" style={{ color: "var(--muted)" }}>{group.hint}</span>
              </div>
              <div className="grid gap-2">
                {items.map((run) => <RunRow key={runKey(run)} run={run} onOpen={() => onOpenRun(run)} />)}
              </div>
            </section>
          );
        })}
      </div>
    </section>
  );
}

function RunRow({ run, onOpen }: { run: RunProjection; onOpen: () => void }) {
  const primary = run.evidence[0];
  const control = {
    label: "MCP 控制面",
    href: `brain-mcp://kanban?board=${encodeURIComponent(run.source.board ?? "")}&card=${run.source.card_id}`,
  };
  return (
    <article className="oc-run-row">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="truncate" style={{ color: "var(--ink)" }}>{run.title}</strong>
          <span className="oc-tag">{STATUS_LABEL[run.native_status]}</span>
          {run.assignee && <span className="oc-tag">@{run.assignee}</span>}
        </div>
        <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span className="mono">card {run.source.card_id}</span>
          <span className="mono">run {run.source.run_id ?? "—"}</span>
          <span>依赖 {run.depends_on.length ? run.depends_on.map((id) => `#${id}`).join(" · ") : "无"}</span>
          {run.last_event && (
            <span title={run.last_event.at ?? "时间未知"}>最近:{run.last_event.summary}{run.last_event.at ? ` · ${run.last_event.at}` : ""}</span>
          )}
        </div>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {primary && <RefLink refItem={primary} />}
        <RefLink refItem={control} />
        <button type="button" className="oc-icon-btn" onClick={onOpen} aria-label={`查看运行详情:${run.title}`} title="查看运行详情">
          <ChevronRight size={15} aria-hidden />
        </button>
      </div>
    </article>
  );
}
