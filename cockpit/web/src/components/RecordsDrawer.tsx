import { useMemo } from "react";
import {
  BookMarked, CircleAlert, FilePenLine, History, ListChecks, MessageSquareText, Play, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { RecordProjection } from "../../../contract/receipt";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";

/**
 * Receipt history, formerly a top-level channel, now a secondary drawer on
 * the tasks page.
 *
 * The demotion criterion: it answers "what already happened," while the
 * four left-column entries all answer "what do you need to do now / what's
 * happening right now." History is a surface for verification, not
 * something scanned daily — a top-level slot is fixed-size founder
 * bandwidth, and putting a low-frequency surface there crowds out a
 * high-frequency one.
 *
 * Only navigation is demoted, not the data itself: the records field in
 * the snapshot is kept in full — the evidence-reveal action's known-refs
 * check relies on it for authorization, and non-founder scoping relies on
 * it too.
 */

const TYPE: Record<RecordProjection["type"], { label: string; Icon: LucideIcon }> = {
  answer: { label: "回答", Icon: MessageSquareText },
  change: { label: "变更", Icon: FilePenLine },
  run: { label: "运行", Icon: Play },
  // a task-type receipt refers to a backlog card (execution layer), a
  // different thing from the tasks tab (WorkItem business layer). The tab
  // claimed that word, so this uses the receipt's own original name
  task: { label: "卡片", Icon: ListChecks },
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

/** A project option. Carries board since a receipt may reference only a
 kanban board, not a project. */
export interface RecordProjectOption {
  slug: string;
  title: string;
  board?: string;
}

/** The sentinel value for the "no project" bucket. */
export const NO_PROJECT = "~none";

/**
 * The project slug a receipt belongs to, using the same criterion as the
 * private side's own project-resolution logic: a direct project reference
 * first, falling back to resolving a board reference to its project.
 *
 * Neither present returns null, landing in the "no project" bucket rather
 * than being filtered out. Answer/change-type receipts often reference
 * only a goal or an internal action — without this bucket, filtering by
 * project would make them vanish silently, and "the filtered result is
 * missing something" is one of the hardest classes of bug to notice.
 */
function recordProject(record: RecordProjection, boardToSlug: Map<string, string>): string | null {
  const refs = [...record.targets, ...record.evidence];
  for (const ref of refs) {
    const project = /^project:\/\/([a-z0-9][a-z0-9-]{0,63})$/.exec(ref.href)?.[1];
    if (project) return project;
  }
  for (const ref of refs) {
    const board = /^kanban:\/\/([a-z0-9][a-z0-9-]{0,63})\//.exec(ref.href)?.[1];
    const slug = board == null ? undefined : boardToSlug.get(board);
    if (slug) return slug;
  }
  return null;
}

function Shell({ onClose, children }: { onClose: () => void; children: React.ReactNode }) {
  return (
    <div
      className="oc-boarddrawer-backdrop"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
    >
      <aside className="oc-boarddrawer oc-histdrawer" role="dialog" aria-modal="true" aria-labelledby="records-drawer-title">
        {children}
      </aside>
    </div>
  );
}

function Head({ onClose, count }: { onClose: () => void; count: number | null }) {
  return (
    <header className="oc-drawer-head">
      <div className="flex min-w-0 items-center gap-2">
        <History size={15} aria-hidden style={{ color: "var(--muted)" }} />
        <h2 id="records-drawer-title" className="m-0 truncate text-[13px] font-semibold" style={{ color: "var(--ink)" }}>
          历史记录
        </h2>
        {count != null && <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{count}</span>}
      </div>
      <button type="button" className="oc-icon-btn" onClick={onClose} aria-label="关闭历史记录" title="关闭">
        <X size={15} aria-hidden />
      </button>
    </header>
  );
}

export function RecordsDrawer({
  records,
  projects,
  project,
  onProject,
  onClose,
  onRemember,
}: {
  records: RecordProjection[] | null;
  projects: RecordProjectOption[];
  /** The current project filter. null means all; the sentinel means only
  receipts with no project. */
  project: string | null;
  onProject: (next: string | null) => void;
  onClose: () => void;
  onRemember?: (candidate: MemoryCandidate) => void;
}) {
  const boardToSlug = useMemo(() => {
    const map = new Map<string, string>();
    for (const option of projects) if (option.board) map.set(option.board, option.slug);
    return map;
  }, [projects]);

  // ownership is computed once per receipt, and filtering and counting
  // share that same result — otherwise a chip's number could stop matching
  // the list length
  const attributed = useMemo(
    () => (records ?? []).map((record) => ({ record, slug: recordProject(record, boardToSlug) })),
    [records, boardToSlug],
  );

  const counts = useMemo(() => {
    const map = new Map<string, number>();
    for (const { slug } of attributed) {
      const key = slug ?? NO_PROJECT;
      map.set(key, (map.get(key) ?? 0) + 1);
    }
    return map;
  }, [attributed]);

  // only lists projects that genuinely have receipts — a row of unclickable
  // zero-count chips is noise, not information
  const chips = useMemo(
    () => projects.filter((option) => (counts.get(option.slug) ?? 0) > 0),
    [projects, counts],
  );
  const orphans = counts.get(NO_PROJECT) ?? 0;

  if (records == null) {
    return (
      <Shell onClose={onClose}>
        <Head onClose={onClose} count={null} />
        <div className="oc-drawer-body">
          <EmptyState
            icon={CircleAlert}
            tone="bad"
            title="记录源不可用或私域尚未升级"
            hint="这里不会拿浏览器历史或空数组冒充审计事实。"
          />
        </div>
      </Shell>
    );
  }

  if (records.length === 0) {
    return (
      <Shell onClose={onClose}>
        <Head onClose={onClose} count={0} />
        <div className="oc-drawer-body">
          <EmptyState
            icon={History}
            tone="good"
            title="权威索引目前为空"
            hint="Records 源已查询成功；后续回答、变更与 Run 回执会出现在这里。"
          />
        </div>
      </Shell>
    );
  }

  const visible = project == null
    ? attributed
    : attributed.filter(({ slug }) => (project === NO_PROJECT ? slug == null : slug === project));

  return (
    <Shell onClose={onClose}>
      <Head onClose={onClose} count={records.length} />

      <div className="oc-histdrawer-filter">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="按项目筛选">
          <button type="button" className="oc-chip" aria-pressed={project == null}
            onClick={() => onProject(null)} title="不按项目筛">
            全部<span className="mono" style={{ color: "var(--muted)" }}>{records.length}</span>
          </button>
          {chips.map((option) => (
            <button
              key={option.slug}
              type="button"
              className="oc-chip"
              aria-pressed={project === option.slug}
              onClick={() => onProject(project === option.slug ? null : option.slug)}
              title={`只看 ${option.title} 的回执`}
            >
              {option.title}
              <span className="mono" style={{ color: "var(--muted)" }}>{counts.get(option.slug)}</span>
            </button>
          ))}
          {/* the "no project" chip always shows when it has any items — proof
              that filtering isn't silently swallowing anything. */}
          {orphans > 0 && (
            <button
              type="button"
              className="oc-chip"
              aria-pressed={project === NO_PROJECT}
              onClick={() => onProject(project === NO_PROJECT ? null : NO_PROJECT)}
              title="回执没挂到任何项目(常见于回答/变更类)"
            >
              无项目<span className="mono" style={{ color: "var(--muted)" }}>{orphans}</span>
            </button>
          )}
          {project != null && (
            <button type="button" className="oc-btn ml-1" onClick={() => onProject(null)}>
              <X size={12} aria-hidden />清除
            </button>
          )}
        </div>
      </div>

      <div className="oc-drawer-body">
        <p className="m-0 mb-2.5 text-xs" style={{ color: "var(--muted)" }}>
          这里只存发生了什么与证据在哪。WorkItem Artifact、回答、Card result 与记忆正文仍留在原真相源。
        </p>
        {visible.length === 0 ? (
          <EmptyState icon={History} tone="good" title="这个项目还没有回执" hint="筛选计数与列表来自同一份 Records 投影。" />
        ) : (
          <section className="grid gap-2" aria-label="回执历史">
            {visible.map(({ record }) => {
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
        )}
      </div>
    </Shell>
  );
}
