import type { MessageItem, Severity } from "../../contract/cockpit.js";
import type { RuntimeCenterPage } from "../../contract/runtime-center.js";
import type { ProjectTask, ProjectTaskPage } from "../../contract/task.js";

function taskHref(project: string, taskId: string): string {
  return `/?${new URLSearchParams({
    v: "map", kind: "projects", obj: `project:${project}`, ptab: "work", task: taskId,
  }).toString()}`;
}

function automationHref(project: string): string {
  return `/?${new URLSearchParams({
    v: "workbench", runtime_view: "schedules", runtime_resource: `project:${project}`,
  }).toString()}`;
}

function origin(project: string) {
  return { kind: "project" as const, slug: project, label: project };
}

function message(input: {
  id: string; severity: Severity; summary: string; project: string; taskId: string;
  guide: string; action?: string; group?: MessageItem["group"];
  resolution?: MessageItem["resolution"];
}): MessageItem {
  const href = taskHref(input.project, input.taskId);
  return {
    id: input.id, severity: input.severity, group: input.group ?? "workflow",
    summary: input.summary,
    evidence_ref: { label: `${input.project} · Task #${input.taskId}`, href },
    ...(input.action ? { action_ref: { label: "进入处理", href: input.action } } : {}),
    guide: input.guide, resolution: input.resolution ?? "acknowledge",
    origin: origin(input.project),
  };
}

function automaticTasks(pages: readonly ProjectTaskPage[]): ProjectTask[] {
  return pages.flatMap((page) => page.tasks).filter((task) => task.execution.mode === "automatic");
}

/**
 * Request-time attention projection. Runtime, Task and triage keep ownership;
 * this function creates no notification state and copies no transcript.
 */
export function automationTodayMessages(
  runtime: RuntimeCenterPage,
  taskPages: readonly ProjectTaskPage[],
): MessageItem[] {
  const tasks = automaticTasks(taskPages);
  const taskByRef = new Map(tasks.map((task) => [`${task.project}:${task.id}`, task]));
  const policyByProject = new Map(runtime.projects.map((policy) => [policy.project, policy]));
  const runnerByRef = new Map(runtime.runners.map((runner) => [runner.runner_ref, runner]));
  const automaticSessions = runtime.sessions.filter((session) =>
    session.context.origin === "automation" || session.binding?.origin === "automation");
  const taskWithExceptionalSession = new Set<string>();
  const out: MessageItem[] = [];

  for (const session of automaticSessions) {
    const project = session.binding?.project ?? session.context.project;
    const taskId = session.binding?.task_id ?? session.context.task_id;
    if (!project || !taskId) continue;
    const key = `${project}:${taskId}`;
    const task = taskByRef.get(key);
    if (session.category === "waiting_human") {
      taskWithExceptionalSession.add(key);
      out.push(message({
        id: `automation-waiting:${session.attempt?.attempt_id ?? session.ref}`,
        severity: "critical", project, taskId,
        summary: `${task?.title ?? `Task #${taskId}`} 正在等你处理`,
        guide: "进入执行现场回答 Agent 的问题；处理完成后 OC 会自动恢复 Prefect。",
        action: `/?${new URLSearchParams({ v: "workbench", workbench: "execution", session: session.ref, project, task: taskId, origin: "automation", entry: "today" }).toString()}`,
        resolution: "source",
      }));
    } else if (session.category === "failed") {
      taskWithExceptionalSession.add(key);
      out.push(message({
        id: `automation-failed:${session.attempt?.attempt_id ?? session.ref}`,
        severity: "high", project, taskId,
        summary: `${task?.title ?? `Task #${taskId}`} 的自动执行失败`,
        guide: "打开 Task 检查失败现场和阻塞原因，决定人工接管或重新进入待办。",
        action: taskHref(project, taskId),
        resolution: "source",
      }));
    } else if (session.category === "running") {
      out.push(message({
        id: `automation-running:${session.attempt?.attempt_id ?? session.ref}`,
        severity: "info", project, taskId, group: "workflow",
        summary: `${task?.title ?? `Task #${taskId}`} 正在自动执行`,
        guide: `${session.machine_name ?? session.machine_ref ?? "已选机器"} · ${session.agent_name ?? session.harness ?? "已选 Agent"}；无需操作。`,
      }));
    } else if (
      (session.category === "completed" || String(session.category) === "idle")
      && task?.status === "done"
    ) {
      out.push(message({
        id: `automation-review:${session.attempt?.attempt_id ?? session.ref}`,
        severity: "info", project, taskId, group: "decision",
        summary: `${task.title} 已完成，等待你验收`,
        guide: "进入 Task 查看执行发现和逐项验收证据；确认后在今日将本项标为完成。",
        action: taskHref(project, taskId),
      }));
    }
  }

  for (const attempt of runtime.attempts ?? []) {
    if (attempt.outcome !== "blocked") continue;
    const key = `${attempt.project}:${attempt.task_id}`;
    if (taskWithExceptionalSession.has(key)) continue;
    const task = taskByRef.get(key);
    taskWithExceptionalSession.add(key);
    out.push(message({
      id: `automation-attempt-blocked:${attempt.attempt_id}:${attempt.updated_at}`,
      severity: "high", project: attempt.project, taskId: attempt.task_id,
      summary: `${task?.title ?? `Task #${attempt.task_id}`} 的自动执行已停止`,
      guide: attempt.outcome_reason
        ? `原因：${attempt.outcome_reason}。打开 Task 查看现场并处理。`
        : "打开 Task 查看自动执行结果与现场，处理后再重新推进。",
      action: taskHref(attempt.project, attempt.task_id), resolution: "source",
    }));
  }

  for (const task of tasks) {
    const key = `${task.project}:${task.id}`;
    if (task.status === "blocked" && !taskWithExceptionalSession.has(key)) {
      out.push(message({
        id: `automation-blocked:${task.project}:${task.id}:${task.revision}`,
        severity: "high", project: task.project, taskId: task.id,
        summary: `${task.title} 的自动执行已阻塞`,
        guide: "打开 Task 检查阻塞原因；若 Agent 未提交材料，可进入执行现场补齐执行发现与验收证据。",
        action: taskHref(task.project, task.id),
        resolution: "source",
      }));
    }
    if (task.status !== "ready") continue;
    const policy = policyByProject.get(task.project);
    const runner = policy?.default_runner_ref ? runnerByRef.get(policy.default_runner_ref) : undefined;
    const reason = task.execution.materials_committed === false ? "执行材料尚未发布完整"
      : !policy?.enabled ? "项目尚未开启自动执行"
      : policy.workspace?.verification !== "confirmed" ? "项目工作区尚未确认"
      : !runner ? "项目尚未选择默认 Agent"
      : runner.availability !== "ready" ? "默认 Agent 当前不可用" : "";
    if (!reason) continue;
    out.push(message({
      id: `automation-unroutable:${task.project}:${task.id}:${task.revision}`,
      severity: "high", project: task.project, taskId: task.id,
      summary: `${task.title} 暂时无法开始：${reason}`,
      guide: "按机器、项目工作区、默认 Agent 的顺序补齐运行配置，Task 会被后台自动消费。",
      action: automationHref(task.project),
      resolution: "source",
    }));
  }
  return out;
}
