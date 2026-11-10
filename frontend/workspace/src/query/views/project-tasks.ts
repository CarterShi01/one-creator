import { TASK_STATUS, type ProjectTask, type ProjectTaskPage,
  type TaskBoardColumnPage, type TaskDagPage, type TaskMutationRequest,
  type TaskRecordPage } from "@oc/contract/task";

const ID = /^[0-9]+$/;
const REQUEST_ID = /^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$/;
const MODES = new Set(["manual", "automatic"]);
/** OC Autopilot machine refs and Agent kinds (ADR 0155). */
const MACHINE = /^machine:\/\/[a-z0-9][a-z0-9._-]{0,127}$/;
const AGENT = /^[a-z][a-z0-9-]{0,63}$/;

function record(value: unknown): Record<string, unknown> {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : {};
}

export function normalizeTask(value: unknown): ProjectTask | null {
  const row = record(value);
  const id = String(row.id ?? "");
  const status = String(row.status ?? "");
  const execution = record(row.execution);
  const dag = record(row.dag);
  const mode = String(execution.mode ?? "manual");
  if (!ID.test(id) || !(TASK_STATUS as readonly string[]).includes(status)
      || !MODES.has(mode)) return null;
  const project = typeof row.project === "string" && row.project ? row.project : null;
  return {
    id, ref: typeof row.ref === "string" && row.ref ? row.ref : `work://task/${id}`,
    context_ref: typeof row.context_ref === "string" && row.context_ref ? row.context_ref : `work://task/${id}/context`,
    project,
    title: String(row.title ?? ""),
    description: String(row.description ?? ""), status: status as ProjectTask["status"],
    assignee: typeof row.assignee === "string" && row.assignee ? row.assignee : null,
    dependencies: Array.isArray(row.dependencies)
      ? row.dependencies.map(String).filter((item) => ID.test(item)) : [],
    dag: {
      root_id: typeof dag.root_id === "string" && ID.test(dag.root_id)
        ? dag.root_id : null,
      root_ids: Array.isArray(dag.root_ids)
        ? dag.root_ids.map(String).filter((item) => ID.test(item)) : [],
      role: new Set(["root", "task", "shared"]).has(String(dag.role))
        ? String(dag.role) as ProjectTask["dag"]["role"] : "unknown",
      size: Number.isInteger(dag.size) && Number(dag.size) > 0 ? Number(dag.size) : null,
    },
    execution: {
      mode: mode as ProjectTask["execution"]["mode"],
      hand: typeof execution.hand === "string" && execution.hand ? execution.hand : null,
      materials_committed: mode !== "automatic" || execution.materials_committed === true,
      unattended: mode === "automatic" && execution.unattended === true,
      machine: mode === "automatic" && execution.unattended === true
        && typeof execution.machine === "string" && MACHINE.test(execution.machine)
        ? execution.machine : null,
      agent: mode === "automatic" && execution.unattended === true
        && typeof execution.agent === "string" && AGENT.test(execution.agent)
        ? execution.agent : null,
    },
    revision: String(row.revision ?? ""),
    ...(typeof row.depth === "number" ? { depth: row.depth } : {}),
  };
}

/** `GET /v1/work/tasks?project=`: the filter is echoed as a slug, "none" or null (every visible Task). */
export function projectTaskPage(tasksValue: unknown): ProjectTaskPage {
  const tasksSource = record(tasksValue);
  const tasks = Array.isArray(tasksSource.tasks)
    ? tasksSource.tasks.flatMap((value) => { const task = normalizeTask(value); return task ? [task] : []; })
    : [];
  return {
    project: typeof tasksSource.project === "string" && tasksSource.project ? tasksSource.project : null,
    count: tasks.length, truncated: tasksSource.truncated === true, tasks,
  };
}

export function taskBoardColumn(value: unknown): TaskBoardColumnPage {
  const source = record(value);
  const status = String(source.status ?? "");
  if (!TASK_STATUS.includes(status as ProjectTask["status"]) || status === "archived") {
    throw new TypeError("invalid Task board status");
  }
  const tasks = Array.isArray(source.tasks)
    ? source.tasks.flatMap((item) => { const task = normalizeTask(item); return task ? [task] : []; })
    : [];
  return {
    schema_version: "oc.task-board-column/2",
    level: source.level === "all" ? "all" : "root",
    status: status as TaskBoardColumnPage["status"],
    project: typeof source.project === "string" && source.project ? source.project : null,
    query: String(source.query ?? ""), count: tasks.length,
    total: Math.max(tasks.length, Number(source.total) || 0), tasks,
    next_cursor: typeof source.next_cursor === "string" && source.next_cursor
      ? source.next_cursor : null,
  };
}

export function taskRecordPage(project: string | null, value: unknown): TaskRecordPage {
  const source = record(value);
  const tasks = Array.isArray(source.tasks)
    ? source.tasks.flatMap((item) => { const task = normalizeTask(item); return task ? [task] : []; })
    : [];
  return {
    schema_version: "oc.task-record-page/1", project,
    query: String(source.query ?? ""), count: tasks.length,
    total: Math.max(tasks.length, Number(source.total) || 0), tasks,
    next_cursor: typeof source.next_cursor === "string" && source.next_cursor
      ? source.next_cursor : null,
  };
}

export function taskDag(value: unknown): TaskDagPage {
  const source = record(value);
  const cards = Array.isArray(source.cards)
    ? source.cards.flatMap((item) => { const task = normalizeTask(item); return task ? [task] : []; })
    : [];
  if (source.truncated === true || cards.length > 100) {
    throw new RangeError("Task DAG exceeded the complete-graph contract");
  }
  const ids = new Set(cards.map((task) => task.id));
  const links = Array.isArray(source.links) ? source.links.flatMap((item) => {
    const row = record(item); const parent = String(row.parent ?? ""); const child = String(row.child ?? "");
    return ids.has(parent) && ids.has(child) ? [{ parent, child }] : [];
  }) : [];
  return {
    schema_version: "oc.task-dag/2",
    project: typeof source.project === "string" && source.project ? source.project : null,
    root_id: String(source.root_id ?? ""), selected_id: String(source.selected_id ?? ""),
    cards, links, truncated: false,
  };
}

export function acceptTaskMutation(value: unknown):
  { ok: true; value: TaskMutationRequest } | { ok: false; reason: string } {
  const row = record(value);
  const action = String(row.action ?? "");
  if (action === "create") {
    const title = String(row.title ?? "").trim();
    const description = String(row.description ?? "");
    const dependencies = Array.isArray(row.dependencies) ? row.dependencies.map(String) : [];
    const acceptance = Array.isArray(row.acceptance)
      ? row.acceptance.map(String).map((item) => item.trim()).filter(Boolean) : [];
    const requiredCapabilities = Array.isArray(row.required_capabilities)
      ? row.required_capabilities.map(String).map((item) => item.trim()).filter(Boolean) : [];
    const executionMode = String(row.execution_mode ?? "manual");
    const requestId = String(row.request_id ?? "");
    if (!title || title.length > 200 || description.length > 100_000
        || dependencies.length > 200 || dependencies.some((id) => !ID.test(id))
        || acceptance.length === 0 || acceptance.length > 100
        || requiredCapabilities.length > 100
        || row.spec != null && (typeof row.spec !== "object" || Array.isArray(row.spec))
        || !MODES.has(executionMode) || requestId && !REQUEST_ID.test(requestId)) return { ok: false, reason: "invalid create Task" };
    const allowed = new Set(["action", "request_id", "title", "description", "dependencies", "assignee",
      "execution_mode", "acceptance", "required_capabilities", "brief", "spec", "use_project_default_agent",
      "unattended", "machine", "agent"]);
    if (Object.keys(row).some((key) => !allowed.has(key))) return { ok: false, reason: "unknown field" };
    if (row.use_project_default_agent != null
        && (row.use_project_default_agent !== true || executionMode !== "automatic" || Boolean(row.assignee))) {
      return { ok: false, reason: "project default Agent requires an unassigned automatic Task" };
    }
    const unattended = row.unattended === true;
    const machine = row.machine == null || row.machine === "" ? "" : String(row.machine);
    const agent = row.agent == null || row.agent === "" ? "" : String(row.agent);
    if (row.unattended != null && row.unattended !== true
        || unattended && executionMode !== "automatic"
        || machine && (!unattended || !MACHINE.test(machine))
        || agent && (!unattended || !AGENT.test(agent))) {
      return { ok: false, reason: "Autopilot needs an automatic Task, a machine:// ref and an Agent id" };
    }
    return { ok: true, value: {
      action, title, description, dependencies,
      acceptance, required_capabilities: requiredCapabilities,
      execution_mode: executionMode as ProjectTask["execution"]["mode"],
      ...(requestId ? { request_id: requestId } : {}),
      ...(typeof row.assignee === "string" && row.assignee ? { assignee: row.assignee } : {}),
      ...(typeof row.brief === "string" && row.brief.trim() ? { brief: row.brief } : {}),
      ...(row.use_project_default_agent === true ? { use_project_default_agent: true as const } : {}),
      ...(unattended ? { unattended: true as const } : {}),
      ...(machine ? { machine } : {}),
      ...(agent ? { agent } : {}),
      ...(row.spec != null && typeof row.spec === "object" && !Array.isArray(row.spec)
        ? { spec: row.spec as import("@oc/contract/task").AffairSpec } : {}),
    } };
  }
  const taskId = String(row.task_id ?? "");
  if (!ID.test(taskId)) return { ok: false, reason: "invalid task_id" };
  if (action === "move") {
    const status = String(row.status ?? "");
    if (!["todo", "running", "blocked", "done"].includes(status)) {
      return { ok: false, reason: "invalid status" };
    }
    return { ok: true, value: { action, task_id: taskId,
      status: status as "todo" | "running" | "blocked" | "done",
      ...(typeof row.expected_revision === "string"
        ? { expected_revision: row.expected_revision } : {}) } };
  }
  if (action === "add_dependency" || action === "remove_dependency") {
    const dependsOn = String(row.depends_on ?? "");
    return ID.test(dependsOn)
      ? { ok: true, value: { action, task_id: taskId, depends_on: dependsOn } }
      : { ok: false, reason: "invalid depends_on" };
  }
  if (action === "archive") return { ok: true, value: { action, task_id: taskId } };
  if (action === "comment") {
    const body = String(row.body ?? "").trim();
    return body && body.length <= 100_000
      ? { ok: true, value: { action, task_id: taskId, body } }
      : { ok: false, reason: "invalid comment" };
  }
  return { ok: false, reason: "invalid action" };
}

export function taskMutationTarget(project: string | null, request: TaskMutationRequest):
  { path: string; body: Record<string, unknown> } {
  if (request.action === "create") {
    const { action: _action, request_id, use_project_default_agent, ...createValues } = request;
    return { path: "/v1/work/tasks", body: {
      ...(project ? { project } : {}), ...createValues,
      ...(request_id ? { idempotency_key: request_id } : {}),
      ...(use_project_default_agent ? { allocation: {
        state: "no_team_required", assignments: [], alternatives: [],
        rationale: project ? "Founder chose to let any Agent serving this Project claim the Task."
          : "Founder chose to let any connected Agent claim the Task.", capability_gaps: [],
      } } : {}),
    } };
  }
  const { action, ...values } = request;
  const path = action === "move" ? "/v1/work/tasks/move"
    : action === "add_dependency" ? "/v1/work/dependencies/add"
    : action === "remove_dependency" ? "/v1/work/dependencies/remove"
    : action === "archive" ? "/v1/work/tasks/archive"
    : "/v1/work/comments";
  return { path, body: { ...values } };
}
