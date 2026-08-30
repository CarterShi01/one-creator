import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { GitFork, LayoutGrid, Plus, RefreshCw } from "lucide-react";
import type { BoardCardBrief, BoardColumn, CardGraph } from "../../../../contract/board";
import { BOARD_COLUMNS } from "../../../../contract/board";
import type { ProjectTask, ProjectTaskPage, TaskExecutionMode,
  TaskMutationRequest } from "../../../../contract/task";
import { fetchProjectTasks, fetchRuntimeCenter, mutateProjectTask } from "../../api";
import { BoardView } from "../BoardView";
import { CardGraphView } from "../CardGraphView";
import { EmptyState } from "../States";
import { TaskExecutionPanel } from "./TaskExecutionPanel";

const MODE_LABEL: Record<TaskExecutionMode, string> = {
  manual: "人工推进", automatic: "Prefect 自动唤起 Hand",
};

function brief(task: ProjectTask): BoardCardBrief {
  return { id: task.id, title: task.title, assignee: task.assignee,
    status: task.status };
}

function graphOf(page: ProjectTaskPage): CardGraph {
  return {
    board: page.board, root_id: page.graph.root_id,
    cards: page.graph.cards.map((task) => ({ ...brief(task), depth: task.depth ?? 0 })),
    links: page.graph.links, truncated: page.graph.truncated,
  };
}

export function ProjectTasksTab({ slug }: { slug: string }) {
  const [page, setPage] = useState<ProjectTaskPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [view, setView] = useState<"board" | "graph">("board");
  const [selected, setSelected] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const refresh = useCallback(async () => {
    setError(null);
    try { setPage(await fetchProjectTasks(slug)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }, [slug]);

  useEffect(() => { setPage(null); setSelected(null); void refresh(); }, [refresh]);

  const board = useMemo(() => {
    if (!page) return null;
    const columns = Object.fromEntries(
      BOARD_COLUMNS.map((column) => [column, [] as BoardCardBrief[]]),
    ) as Record<BoardColumn, BoardCardBrief[]>;
    for (const task of page.tasks) {
      if (BOARD_COLUMNS.includes(task.status as BoardColumn)) {
        columns[task.status as BoardColumn].push(brief(task));
      }
    }
    const truncated = Object.fromEntries(
      BOARD_COLUMNS.map((column) => [column, false]),
    ) as Record<BoardColumn, boolean>;
    return { label: `${slug} 项目任务`, columns, truncated };
  }, [page, slug]);

  const selectedTask = page?.tasks.find((task) => task.id === selected) ?? null;

  const mutate = async (request: TaskMutationRequest) => {
    setBusy(true); setError(null);
    try { await mutateProjectTask(slug, request); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { setBusy(false); }
  };

  if (!page && !error) return <p className="text-sm" style={{ color: "var(--muted)" }}>正在读取 Kanboard…</p>;
  if (!page) return <EmptyState title="Kanboard Task 不可达" hint={error ?? "请稍后重试。"} />;

  return (
    <div className="grid gap-4">
      <header className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <span className="oc-eyebrow">Kanboard authority</span>
          <p className="m-0 mt-1 text-sm"><span className="mono">{page.board}</span> · {page.tasks.length} 个 Task</p>
        </div>
        <button type="button" className={`oc-btn${view === "board" ? " active" : ""}`}
          onClick={() => setView("board")}><LayoutGrid size={13} aria-hidden />看板</button>
        <button type="button" className={`oc-btn${view === "graph" ? " active" : ""}`}
          onClick={() => setView("graph")}><GitFork size={13} aria-hidden />DAG</button>
        <button type="button" className="oc-btn" disabled={busy} onClick={() => void refresh()}>
          <RefreshCw size={13} aria-hidden />刷新
        </button>
        <button type="button" className="oc-btn action-primary" onClick={() => setCreating(!creating)}>
          <Plus size={13} aria-hidden />新建 Task
        </button>
      </header>

      {error && <p role="alert" className="m-0 text-sm" style={{ color: "var(--crit)" }}>{error}</p>}
      {creating && <CreateTaskForm project={slug} disabled={busy} onCancel={() => setCreating(false)}
        onCreate={async (request) => { await mutate(request); setCreating(false); }} />}

      {page.tasks.length === 0 ? (
        <EmptyState title="这个项目还没有 Task" hint="新建第一张 Task 后，就能在同一处管理状态和 DAG 依赖。" />
      ) : view === "board" && board ? (
        <BoardView board={board} onOpenCard={(card) => setSelected(card.id)} />
      ) : (
        <CardGraphView graph={graphOf(page)} onOpenCard={(card) => setSelected(card.id)} />
      )}

      {selectedTask && <TaskDetail task={selectedTask} busy={busy}
        onMove={(status) => void mutate({ action: "move", task_id: selectedTask.id, status,
          expected_revision: selectedTask.revision })}
        onAddDependency={(dependsOn) => void mutate({ action: "add_dependency",
          task_id: selectedTask.id, depends_on: dependsOn })}
        onRemoveDependency={(dependsOn) => void mutate({ action: "remove_dependency",
          task_id: selectedTask.id, depends_on: dependsOn })}
        onArchive={() => void mutate({ action: "archive", task_id: selectedTask.id })} />}

      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
        Ready 由依赖是否全部 Done 动态推导；Prefect 和 Omnigent 的运行状态不复制到 Task。
      </p>
    </div>
  );
}

function CreateTaskForm({ project, disabled, onCancel, onCreate }: {
  project: string; disabled: boolean; onCancel: () => void;
  onCreate: (request: Extract<TaskMutationRequest, { action: "create" }>) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [dependencies, setDependencies] = useState("");
  const [mode, setMode] = useState<TaskExecutionMode>("manual");
  const [assignee, setAssignee] = useState("");
  const [profiles, setProfiles] = useState<Array<{ name: string; hand: string }>>([]);
  const [readiness, setReadiness] = useState("");
  useEffect(() => {
    void fetchRuntimeCenter().then((page) => {
      setProfiles(page.team.profiles
        .filter((row) => row.project === "*" || row.project === project)
        .map((row) => ({ name: row.name, hand: row.hand })));
      const policy = page.projects.find((row) => row.project === project);
      if (!policy?.enabled) setReadiness("这个 Project 尚未启用自动化");
      else if (policy.workspace?.verification !== "confirmed") setReadiness("Project 工作区尚未确认");
      else setReadiness("");
    }).catch(() => { setProfiles([]); setReadiness("运行中心暂时不可用"); });
  }, [project]);
  const selectedProfile = profiles.find((row) => row.name === assignee);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const ids = dependencies.split(/[\s,]+/).map((item) => item.trim()).filter(Boolean);
    void onCreate({ action: "create", title: title.trim(), description,
      dependencies: ids, execution_mode: mode,
      ...(assignee.trim() ? { assignee: assignee.trim() } : {}) });
  };
  return (
    <form className="oc-surface grid gap-3 p-4" onSubmit={submit}>
      <div className="grid gap-3 md:grid-cols-2">
        <label className="grid gap-1"><span className="oc-eyebrow">标题</span>
          <input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
        <label className="grid gap-1"><span className="oc-eyebrow">执行模式</span>
          <select value={mode} onChange={(event) =>
            setMode(event.target.value as TaskExecutionMode)}>
            {Object.entries(MODE_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
        <label className="grid gap-1 md:col-span-2"><span className="oc-eyebrow">说明</span>
          <textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
        <label className="grid gap-1"><span className="oc-eyebrow">依赖 Task ID</span>
          <input placeholder="例如 12, 18" value={dependencies} onChange={(event) => setDependencies(event.target.value)} /></label>
        <label className="grid gap-1"><span className="oc-eyebrow">Team Profile assignee</span>
          <select required={mode === "automatic"} value={assignee}
            onChange={(event) => setAssignee(event.target.value)}>
            <option value="">{mode === "automatic" ? "选择 Team Profile" : "未指派"}</option>
            {profiles.map((profile) => <option key={profile.name} value={profile.name}>
              {profile.name} · {profile.hand}
            </option>)}
          </select></label>
        <div className="grid content-center gap-1"><span className="oc-eyebrow">执行 Hand</span>
          <span className="text-sm">{selectedProfile?.hand ?? "由所选 Profile 决定"}</span>
          {mode === "automatic" && readiness && <span className="text-xs" style={{ color: "var(--crit)" }}>
            {readiness}；Task 可以创建，但会在条件满足前保持未派发。
          </span>}
        </div>
      </div>
      <div className="flex gap-2"><button className="oc-btn action-primary" disabled={disabled || !title.trim()}>创建</button>
        <button type="button" className="oc-btn" disabled={disabled} onClick={onCancel}>取消</button></div>
    </form>
  );
}

function TaskDetail({ task, busy, onMove, onAddDependency, onRemoveDependency, onArchive }: {
  task: ProjectTask; busy: boolean;
  onMove: (status: "todo" | "running" | "blocked" | "done") => void;
  onAddDependency: (taskId: string) => void; onRemoveDependency: (taskId: string) => void;
  onArchive: () => void;
}) {
  const [dependency, setDependency] = useState("");
  return (
    <section className="oc-surface grid gap-3 p-4" aria-label={`Task ${task.id}`}>
      <div><span className="oc-eyebrow">Task #{task.id}</span><h3 className="m-0 mt-1 text-base">{task.title}</h3></div>
      {task.description && <p className="m-0 whitespace-pre-wrap text-sm">{task.description}</p>}
      <div className="flex flex-wrap gap-2 text-xs" style={{ color: "var(--muted)" }}>
        <span>状态 {task.status}</span><span>模式 {MODE_LABEL[task.execution.mode]}</span>
        <span>负责人 {task.assignee ?? "未指派"}</span>
        <span>Hand {task.execution.hand ?? "未指定"}</span>
        <span>依赖 {task.dependencies.join(", ") || "无"}</span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input className="min-w-32" inputMode="numeric" placeholder="依赖 Task ID"
          value={dependency} onChange={(event) => setDependency(event.target.value)} />
        <button type="button" className="oc-btn" disabled={busy || !/^[0-9]+$/.test(dependency)}
          onClick={() => { onAddDependency(dependency); setDependency(""); }}>添加依赖</button>
        {task.dependencies.map((id) => <button key={id} type="button" className="oc-btn"
          disabled={busy} onClick={() => onRemoveDependency(id)}>移除依赖 #{id}</button>)}
      </div>
      <div className="flex flex-wrap gap-2">
        {(["todo", "running", "blocked", "done"] as const).map((status) => (
          <button key={status} type="button" className="oc-btn" disabled={busy || task.status === status}
            onClick={() => onMove(status)}>{status}</button>
        ))}
        <button type="button" className="oc-btn" disabled={busy} onClick={onArchive}>归档</button>
      </div>
      <TaskExecutionPanel task={task} />
    </section>
  );
}
