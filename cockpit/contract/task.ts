/** Kanboard-authoritative Project Task surface. */

export const TASK_STATUS = [
  "todo", "ready", "running", "blocked", "done", "archived",
] as const;
export type TaskStatus = (typeof TASK_STATUS)[number];

export type TaskExecutionMode = "manual" | "automatic";

export interface ProjectTask {
  id: string;
  ref: string;
  project: string;
  board: string;
  title: string;
  description: string;
  status: TaskStatus;
  assignee: string | null;
  dependencies: string[];
  root_task_id: string | null;
  execution: {
    mode: TaskExecutionMode;
    lane_ref: string | null;
    hand_ref: string | null;
    host_selector: string | null;
  };
  revision: string;
  depth?: number;
}

export interface ProjectTaskPage {
  observed_at: string;
  project: string;
  board: string;
  tasks: ProjectTask[];
  graph: {
    root_id: string;
    cards: ProjectTask[];
    links: Array<{ parent: string; child: string }>;
    truncated: boolean;
  };
}

export type TaskMutationRequest =
  | { action: "create"; title: string; description?: string; dependencies?: string[];
      assignee?: string; execution_mode?: TaskExecutionMode; hand_ref?: string;
      host_selector?: string; lane_ref?: string }
  | { action: "move"; task_id: string; status: "todo" | "running" | "blocked" | "done";
      expected_revision?: string }
  | { action: "add_dependency" | "remove_dependency"; task_id: string; depends_on: string }
  | { action: "archive"; task_id: string }
  | { action: "comment"; task_id: string; body: string };
