/** Work-authoritative Task surface; a Task may optionally belong to a Project (ADR 0156). */

/** The `project` filter value that selects Tasks without a Project. */
export const NO_PROJECT = "none";

export const TASK_STATUS = [
  "todo", "ready", "running", "blocked", "done", "archived",
] as const;
export type TaskStatus = (typeof TASK_STATUS)[number];

/**
 * The one set of Task status words people see (round two 02-18): the board,
 * the dependency graph, the project facts and the phone all use these.
 * 「可以开始」 is derived (a 待办 Task whose dependencies are done).
 */
export const TASK_STATUS_LABEL: Readonly<Record<TaskStatus, string>> = {
  todo: "待办", ready: "可以开始", running: "进行中", blocked: "卡住", done: "完成", archived: "已归档",
};

export type TaskExecutionMode = "manual" | "automatic";


export interface AffairSpec {
  objective: string;
  desired_outcomes: string[];
  success_criteria: string[];
  in_scope: string[];
  out_of_scope: string[];
  constraints: string[];
  assumptions: string[];
  source_refs: string[];
}

export interface TaskDagMembership {
  /** Read projection of stable affair membership, independent of prerequisite links. */
  root_id: string | null;
  root_ids: string[];
  role: "root" | "task" | "shared" | "unknown";
  size: number | null;
}

export interface TaskInputBinding {
  ref: string;
  version?: { etag?: string; graph_version?: Readonly<Record<string, unknown>> } | null;
  required: boolean;
  usage: string;
}

export interface TaskInputCandidate {
  ref: string;
  name: string;
  kind: string;
  node_id?: string;
  description?: string;
}

export interface TaskInputsView {
  schema: "oc.work-inputs/1";
  task_ref: string;
  complete: boolean;
  documents: Array<{ ref: string; content: string; bytes: number; required: boolean; truncated: boolean; usage: string }>;
  methods: Array<{ ref: string; content: string; bytes: number; required: boolean; truncated: boolean; usage: string }>;
  omissions: Array<{ ref: string; reason: string; required: boolean }>;
  budget: { limit_bytes: number; content_bytes: number; remaining_bytes: number };
}

export interface ProjectTask {
  id: string;
  /** `work://task/{id}` */
  ref: string;
  /** `work://task/{id}/context` */
  context_ref: string;
  /** null for a Task without a Project. */
  project: string | null;
  title: string;
  description: string;
  status: TaskStatus;
  assignee: string | null;
  dependencies: string[];
  affair_ref?: string;
  dependency_edges?: Array<{ depends_on: string; scope: "task" | "affair" }>;
  context_bindings?: TaskInputBinding[];
  plan_pending?: string | null;
  affair_control?: string | null;
  affair_summary?: {
    state: TaskStatus; members_total: number; members_done: number;
    running: number; blocked: number; ready: number; integration_pending: boolean;
  };
  dag: TaskDagMembership;
  execution: {
    mode: TaskExecutionMode;
    hand: string | null;
    materials_committed?: boolean;
    /** 托管: a hosting computer of the person runs it. */
    unattended?: boolean;
    /** The computer a hosted Task must run on; null means any. */
    machine?: string | null;
    /** The Agent kind a hosted Task must run with; null means any ready Agent. */
    agent?: string | null;
  };
  revision: string;
  depth?: number;
  /** Detail read only: a pinned member has a newer version and dispatch waits for 换到当前版本. */
  upgrade_required?: boolean;
}

/** `GET /v1/work/tasks?project=`: no project lists every visible Task; `none` only those without one. */
export interface ProjectTaskPage {
  /** The filter as given: a slug, "none", or null for every visible Task. */
  project: string | null;
  count: number;
  truncated: boolean;
  tasks: ProjectTask[];
}

export interface TaskBoardColumnPage {
  schema_version: "oc.task-board-column/2";
  /** root = one card per complete affair; all is reserved for internal attention reads. */
  level: "root" | "all";
  status: Exclude<TaskStatus, "archived">;
  /** The filter as given: a slug, "none", or null for every visible Task. */
  project: string | null;
  query: string;
  count: number;
  total: number;
  tasks: ProjectTask[];
  next_cursor: string | null;
}

export interface TaskDagPage {
  schema_version: "oc.task-dag/2";
  /** The selected Task's Project, or null. */
  project: string | null;
  root_id: string;
  selected_id: string;
  cards: ProjectTask[];
  links: Array<{ parent: string; child: string }>;
  truncated: false;
  external_prerequisites?: Array<{ ref: string; id?: string; title?: string; status?: string; available: boolean }>;
}

export interface TaskContextDocument {
  name: "spec.md" | "brief.md" | "inherited.md" | "notes.md" | "findings.md" | "acceptance.md";
  edge: "spec" | "contract" | "inherited" | "notes" | "findings" | "acceptance";
  audience: "agent" | "human" | "human+downstream";
  managed: boolean;
  present: boolean;
  ref: string;
  content: string;
  bytes: number;
  etag: string | null;
  truncated: boolean;
}

export interface TaskContextView {
  schema_version: "oc.task-context-view/2";
  task_ref: string;
  root_task_id: string | null;
  scope: "task";
  trust: "working" | "archived";
  context_ref: string;
  documents: TaskContextDocument[];
}

export type TaskMutationRequest =
  | { action: "create"; request_id?: string; title: string;
      /** Omit (or "none") for a Task without a Project. */
      project?: string;
      description?: string; dependencies?: string[];
      assignee?: string; execution_mode?: TaskExecutionMode; acceptance?: string[];
      required_capabilities?: string[]; brief?: string; spec?: AffairSpec;
      /** Open the automatic Task to any Agent serving the Project instead of a Team Profile. */
      use_project_default_agent?: true;
      /** Run the automatic Task on a hosting computer (托管), optionally on one computer and with one Agent. */
      unattended?: true; machine?: string; agent?: string }
  | { action: "move"; task_id: string; status: "todo" | "running" | "blocked" | "done";
      expected_revision?: string }
  | { action: "add_dependency" | "remove_dependency"; task_id: string; depends_on: string;
      dependency_scope?: "task" | "affair"; expected_revision?: string }
  | { action: "archive"; task_id: string };

/**
 * One comment on a Task (shown as 补充说明), oldest first in its progress
 * timeline. Not the Agent's own notes.md in the Task Context.
 */
export interface TaskComment {
  readonly comment_id: string;
  readonly author: string;
  /** The Agent connection the comment came through; null when the person wrote it. */
  readonly via?: string | null;
  readonly body: string;
  readonly created_at: string;
}

export interface TaskCommentPage {
  readonly project: string | null;
  readonly task_id: string;
  readonly count: number;
  readonly comments: readonly TaskComment[];
}
