/** Kanboard-authoritative Project Task surface. */

export const TASK_STATUS = [
  "todo", "ready", "running", "blocked", "done", "archived",
] as const;
export type TaskStatus = (typeof TASK_STATUS)[number];

export type TaskExecutionMode = "manual" | "automatic";

export interface TaskDagMembership {
  /** Derived from native dependency links on every read; never persisted. */
  root_id: string | null;
  root_ids: string[];
  role: "root" | "task" | "shared" | "unknown";
  size: number | null;
}

export interface ProjectTask {
  id: string;
  ref: string;
  context_ref: string;
  project: string;
  board: string;
  title: string;
  description: string;
  status: TaskStatus;
  assignee: string | null;
  dependencies: string[];
  dag: TaskDagMembership;
  execution: {
    mode: TaskExecutionMode;
    hand: string | null;
    materials_committed?: boolean;
  };
  revision: string;
  depth?: number;
}

export interface ProjectTaskPage {
  observed_at: string;
  project: string;
  board: string;
  tasks: ProjectTask[];
}

export interface TaskBoardColumnPage {
  schema_version: "oc.task-board-column/2";
  /** root = one card per complete affair; all is reserved for internal attention reads. */
  level: "root" | "all";
  status: Exclude<TaskStatus, "archived">;
  project: string | null;
  query: string;
  count: number;
  total: number;
  tasks: ProjectTask[];
  next_cursor: string | null;
}

export interface TaskDagPage {
  schema_version: "oc.task-dag/2";
  project: string;
  board: string;
  root_id: string;
  selected_id: string;
  cards: ProjectTask[];
  links: Array<{ parent: string; child: string }>;
  truncated: false;
}

export interface TaskContextDocument {
  name: "brief.md" | "inherited.md" | "notes.md" | "findings.md" | "acceptance.md";
  edge: "contract" | "inherited" | "notes" | "findings" | "acceptance";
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
  schema_version: "oc.task-context-view/1";
  task_ref: string;
  context_ref: string;
  documents: TaskContextDocument[];
}

export type TaskMutationRequest =
  | { action: "create"; request_id?: string; title: string; description?: string; dependencies?: string[];
      assignee?: string; execution_mode?: TaskExecutionMode; acceptance?: string[];
      required_capabilities?: string[]; brief?: string }
  | { action: "move"; task_id: string; status: "todo" | "running" | "blocked" | "done";
      expected_revision?: string }
  | { action: "add_dependency" | "remove_dependency"; task_id: string; depends_on: string }
  | { action: "archive"; task_id: string }
  | { action: "comment"; task_id: string; body: string };
