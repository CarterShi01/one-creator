import type { CronJobProjection } from "./board.js";
import type {
  AreaCard,
  FocusFrame,
  GoalCard,
  InfraGroup,
  MessageItem,
  ProjectGroup,
  TeamSummary,
} from "./cockpit.js";
import type {
  DeskProjection,
  MemoryProjection,
  StorageHealthProjection,
} from "./authority-read.js";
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
  messages: MessageItem[];
  sources: Record<string, SourceObservation>;
}

/** Space route composition for Goal, Project, Team and Infra navigation. */
export interface SpacePage {
  observed_at: string;
  areas: AreaCard[];
  goals: GoalCard[];
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
  infra_findings: string[];
  sources: Record<string, SourceObservation>;
}

export interface SpaceIndexPage {
  kind: "projects" | "goals";
  observed_at: string;
  areas: AreaCard[];
  projects: import("./cockpit.js").ProjectCard[];
  goals: GoalCard[];
  count: number;
  total: number;
  next_cursor: string | null;
  sources: Record<string, SourceObservation>;
}

/** One selected Space object plus only its related message metadata. */
export interface ResourcePage extends SpacePage {
  messages: MessageItem[];
}

export interface AutomationPage {
  observed_at: string;
  jobs: CronJobProjection[] | null;
  scheduler: import("./authority-read.js").SchedulerProjection | null;
  source: SourceObservation;
}

export interface KnowledgePage {
  observed_at: string;
  notebook: NotebookIndexEntry[] | null;
  memory: MemoryProjection | null;
  sources: Record<string, SourceObservation>;
}

export interface DeskPage {
  observed_at: string;
  desk: DeskProjection | null;
  source: SourceObservation;
}

export interface SystemPage {
  observed_at: string;
  sources: Record<string, SourceObservation>;
  storage: StorageHealthProjection | null;
}

export interface CreateOptions {
  observed_at: string;
  projects: ProjectGroup[];
  areas: AreaCard[];
  goals: GoalCard[];
  team: TeamSummary;
  infra: InfraGroup[];
}
