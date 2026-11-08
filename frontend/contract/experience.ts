import type { CronJobProjection } from "./board.js";
import type {
  FocusFrame,
  InfraGroup,
  ProjectGroup,
  TeamSummary,
} from "./cockpit.js";
import type { StorageHealthProjection } from "./authority-read.js";
import type { NotebookIndexEntry } from "./notebook.js";

/** One independently observed section of a composed experience response. */
export interface SectionObservation {
  state: "ok" | "empty" | "partial" | "unavailable" | "error";
  observed_at: string;
  detail?: string;
}

export type SourceObservation = {
  ok: boolean;
  state?: SectionObservation["state"];
  detail?: string;
  fetched_at?: string | null;
};

/** The bounded Today response. It is a request-time composition, not a snapshot. */
export interface CockpitOverview {
  assembled_at: string;
  focus: FocusFrame;
  sources: Record<string, SourceObservation>;
}

/** Space route composition for Project, Team, Work and Architecture. */
export interface SpacePage {
  observed_at: string;
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
  infra_findings: string[];
  sources: Record<string, SourceObservation>;
}

export interface SpaceIndexPage {
  kind: "projects";
  observed_at: string;
  projects: import("./cockpit.js").ProjectCard[];
  count: number;
  total: number;
  next_cursor: string | null;
  sources: Record<string, SourceObservation>;
}

export interface ResourcePage extends SpacePage {}

export interface AutomationPage {
  observed_at: string;
  jobs: CronJobProjection[] | null;
  scheduler: import("./authority-read.js").SchedulerProjection | null;
  source: SourceObservation;
}

export interface NotebookPage {
  observed_at: string;
  notebook: NotebookIndexEntry[] | null;
  sources: Record<string, SourceObservation>;
}

export interface SystemPage {
  observed_at: string;
  sources: Record<string, SourceObservation>;
  storage: StorageHealthProjection | null;
}

export interface CreateOptions {
  observed_at: string;
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
}
