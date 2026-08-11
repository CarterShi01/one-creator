import { useMemo } from "react";
import {
  BookMarked, CircleAlert, FilePenLine, History, ListChecks, MessageSquareText, Play, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { RecordProjection } from "../../../contract/receipt";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";

/**
 * 回执历史(原「记录」一级频道)—— 现为「任务」页的二级抽屉。
 *
 * 降级的判据:它回答的是「**已经发生了什么**」,而左栏四项(收件箱 · 行动 | 任务 · 定时)
 * 全是「**现在要你怎样 / 现在正在怎样**」。历史是查证时才进的面,不是每天扫的面 ——
 * 一级位是创始人带宽的固定尺寸(ADR 0062),放一个低频面在那里,等于把高频面挤下去。
 *
 * ★ **只降导航,不降数据面**:`snapshot.records` 整条保留 —— `actions/registry.ts`
 * 的 `knownRefs()` 靠它授权 `ui.reveal-evidence`,partner 作用域也靠它裁剪。
 */

const TYPE: Record<RecordProjection["type"], { label: string; Icon: LucideIcon }> = {
  answer: { label: "回答", Icon: MessageSquareText },
  change: { label: "变更", Icon: FilePenLine },
  run: { label: "运行", Icon: Play },
  // `task` 回执指的是 **Backlog Card**(执行层),与「任务」tab(WorkItem 业务层)不是一回事。
  // tab 拿走了「任务」这个词,这里就叫它本来的名字。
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

/** 项目选项。带 `board` 是因为回执可能只挂 `kanban://`,没有 `project://`。 */
export interface RecordProjectOption {
  slug: string;
  title: string;
  board?: string;
}

/** 「无项目」桶的哨兵值。 */
export const NO_PROJECT = "~none";

/**
 * 回执归属的项目 slug。判据与 `panel/src/principal.ts::refProject` 同源:
 * `project://<slug>` 直取;取不到再用 `kanban://<board>/` 经 board→项目 回退。
 *
 * ★ 两者都没有 → 返回 `null`,落**「无项目」桶**,而不是被筛掉。
 * answer / change 类回执常常只挂 `goal://` 或 `cockpit://` —— 没有这个桶,
 * 一按项目筛选它们就静默消失,而"筛完少了东西"是最难发现的那类错。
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
  /** 当前项目筛选。`null` = 全部;`NO_PROJECT` = 只看无项目归属的回执。 */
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

  // 每条回执算一次归属,筛选与计数**用同一份结果** —— 否则 chip 上的数字和列表长度会对不上。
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

  // 只列**真的有回执**的项目 —— 一排点不动的 0 计数 chip 是噪音,不是信息。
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
          {/* 「无项目」永远显示(只要有):它是筛选**没有吞东西**的证据。 */}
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
