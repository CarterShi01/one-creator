import { ChevronRight } from "lucide-react";
import { EmptyState } from "../States";
import type { WorkItemProjection } from "../../../../contract/work-item";

/**
 * The project's business work, and — the actual fix here — reachable.
 *
 * The old "当前活动" section rendered each WorkItem as a line of plain text.
 * Everything a person would want next (open it, see its board, see why it is
 * blocked) lived one click away on the tasks channel, and there was no click:
 * the project page and the tasks page were two disconnected worlds showing the
 * same objects. The rows are buttons now, landing on the same detail view the
 * tasks channel opens, so there is exactly one WorkItem surface rather than a
 * real one and a decorative one.
 */

const STATE_LABEL: Record<WorkItemProjection["execution_state"], string> = {
  pending: "绑定中",
  ready: "待启动",
  running: "进行中",
  blocked: "阻塞",
  "awaiting-acceptance": "待整体验收",
  completed: "已完成",
  canceled: "已取消",
  unknown: "未知",
};

/** Which states deserve visual weight: something stuck needs a person. */
const TONE: Partial<Record<WorkItemProjection["execution_state"], string>> = {
  blocked: "var(--crit)",
  "awaiting-acceptance": "var(--warn)",
  running: "var(--ok)",
};

export function WorkItemTab({
  workitems,
  slug,
  onOpenWorkItem,
}: {
  /** `null` = WorkItem Store 不可达；`[]` = 权威确认这个项目没有工作项。 */
  workitems: WorkItemProjection[] | null;
  slug: string;
  onOpenWorkItem?: (id: string) => void;
}) {
  if (workitems == null) {
    return (
      <EmptyState
        title="WorkItem Store 不可达"
        hint="读不到工作项，不等于这个项目没有在做的事。"
      />
    );
  }

  const rows = workitems.filter((item) => item.project.href === `project://${slug}`);

  if (rows.length === 0) {
    return (
      <EmptyState
        title="这个项目没有工作项"
        hint={`权威已确认 ${slug} 名下当前没有 WorkItem。`}
      />
    );
  }

  return (
    <div className="grid gap-2" style={{ maxWidth: "var(--measure)" }}>
      {rows.map((item) => {
        const tone = TONE[item.execution_state];
        const roles = item.current_roles?.map((role) => role.label).join("、");
        const exceptions = item.exceptions ?? [];
        return (
          <button
            key={item.id}
            type="button"
            className="oc-surface grid gap-1.5 px-3 py-2.5 text-left"
            style={{ borderColor: tone ?? "var(--line)" }}
            onClick={() => onOpenWorkItem?.(item.id)}
            disabled={!onOpenWorkItem}
          >
            <span className="flex items-baseline gap-2">
              <span className="min-w-0 flex-1 truncate" style={{ color: "var(--ink)" }}>
                {item.title}
              </span>
              <span className="mono flex-none text-[11px]" style={{ color: tone ?? "var(--muted)" }}>
                {STATE_LABEL[item.execution_state]}
              </span>
              {onOpenWorkItem && <ChevronRight size={13} aria-hidden style={{ color: "var(--muted)" }} />}
            </span>
            <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
              <span className="mono">{item.id}</span>
              {/* "Role 不可知" rather than blank: an unknown assignee is a fact
                  worth showing, not an empty cell to skip past */}
              <span>{roles || "Role 不可知"}</span>
              {exceptions.map((exception) => (
                <span key={exception.kind} style={{ color: "var(--warn)" }}>
                  {exception.summary}
                </span>
              ))}
            </span>
          </button>
        );
      })}
    </div>
  );
}
