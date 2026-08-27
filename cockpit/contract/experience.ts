import type { BoardProjection, CardGraph, CronJobProjection } from "./board.js";
import type {
  AreaCard,
  FocusFrame,
  GoalCard,
  InfraGroup,
  MessageItem,
  ProjectGroup,
  TeamSummary,
} from "./cockpit.js";
import type { RecordProjection } from "./receipt.js";
import type { RunProjection } from "./run.js";
import type {
  ActivityPanoramaSource,
  DeskProjection,
  MemoryProjection,
  RunnerNodeSource,
  StorageHealthProjection,
  IndexEntry,
} from "./authority-read.js";
import type { WorkItemProjection } from "./work-item.js";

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
  workitems: WorkItemProjection[] | null;
  sources: Record<string, SourceObservation>;
}

/** Work route inventory. Large bodies and subgraphs remain on-demand. */
export interface WorkPage {
  observed_at: string;
  workitems: WorkItemProjection[] | null;
  runs: RunProjection[] | null;
  runners: RunnerNodeSource[] | null;
  records: RecordProjection[] | null;
  boards: BoardProjection[] | null;
  graphs: CardGraph[] | null;
  sources: Record<string, SourceObservation>;
}

export interface WorkItemPage {
  observed_at: string;
  item: WorkItemProjection;
  graph: CardGraph | null;
}

/** One run deep-link. Its execution graph is fetched only for this card. */
export interface RunPage {
  observed_at: string;
  run: RunProjection | null;
  graph: CardGraph | null;
}

/** Space route composition for Goal, Project, Team and Infra navigation. */
export interface SpacePage {
  observed_at: string;
  areas: AreaCard[];
  goals: GoalCard[];
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
  activity: ActivityPanoramaSource | null;
  infra_findings: string[];
  sources: Record<string, SourceObservation>;
}

/** One selected Space object plus only its related activity metadata. */
export interface ResourcePage extends SpacePage {
  messages: MessageItem[];
  workitems: WorkItemProjection[] | null;
}

export interface AutomationPage {
  observed_at: string;
  jobs: CronJobProjection[] | null;
  source: SourceObservation;
}

export interface KnowledgePage {
  observed_at: string;
  notebook: IndexEntry[] | null;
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
  runners: RunnerNodeSource[] | null;
}

export interface CreateOptions {
  observed_at: string;
  projects: ProjectGroup[];
  areas: AreaCard[];
  goals: GoalCard[];
  team: TeamSummary;
  infra: InfraGroup[];
}
