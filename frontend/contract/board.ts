/** Shared presentation types for Work Tasks and scheduled jobs. */

export const BOARD_CARD_STATUS = [
  "todo", "ready", "running", "blocked", "done", "archived", "unknown",
] as const;
export type BoardCardStatus = (typeof BOARD_CARD_STATUS)[number];

/** Work has four lifecycle states; Ready is a dependency-derived view. */
export const BOARD_COLUMNS = ["todo", "ready", "running", "blocked", "done"] as const;
export type BoardColumn = (typeof BOARD_COLUMNS)[number];

export interface BoardCardBrief {
  id: string;
  title: string;
  assignee: string | null;
  status: BoardCardStatus;
}

export interface CardGraphNode extends BoardCardBrief {
  depth: number;
}

/** Edge parent → child means child depends on parent. */
export interface CardGraph {
  /** The listing filter (slug, "none" or null) or, for one DAG, its Project. */
  project: string | null;
  root_id: string;
  cards: CardGraphNode[];
  links: Array<{ parent: string; child: string }>;
  truncated: boolean;
}

export const CRON_STATE = ["idle", "running", "disabled", "error", "unknown"] as const;
export type CronState = (typeof CRON_STATE)[number];

export interface CronJobProjection {
  id: string;
  name: string;
  schedule: string;
  schedule_display: string | null;
  enabled: boolean;
  state: CronState;
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null;
  last_error: string | null;
  profile: string | null;
  model: string | null;
  provider: string | null;
  skills: string[];
  deliver: string | null;
  repeat: boolean | null;
  no_agent: boolean;
  has_prompt: boolean;
  has_script: boolean;
  /** Optional stable relations. Their display-name counterparts are not identities. */
  project_ref?: string;
  profile_ref?: string;
  last_session_ref?: string;
}
