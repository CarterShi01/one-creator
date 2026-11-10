/** Small, read-only projections used by the Mobile Next terminal. */
export interface MobileNextSource {
  readonly availability: "available" | "partial" | "unavailable";
  readonly detail?: string;
}

/** One whole affair (root Task) that an Agent is working on right now. */
export interface MobileNextWorkItem {
  /** null for a Task without a Project (ADR 0156). */
  readonly project: string | null;
  /** The canonical root Task, even when the held lease belongs to a child Task. */
  readonly root_task_id: string;
  readonly title: string;
  /** `waiting_human` when any held Task in the affair has an open question. */
  readonly status: "active" | "waiting_human";
  /** The Agent holding the most urgent Task (its own label). */
  readonly agent: string | null;
  /** The holder's latest progress report, if any. */
  readonly progress: string | null;
  readonly updated_at: string | null;
  /** Held Tasks inside this affair; the first one is the most urgent. */
  readonly active_task_ids: readonly string[];
}

export interface MobileNextWorkPage {
  readonly schema_version: "oc.mobile-next-work/2";
  readonly observed_at: string;
  readonly partial: boolean;
  readonly sources: {
    readonly dispatch: MobileNextSource;
    readonly task_graph: MobileNextSource;
  };
  readonly items: readonly MobileNextWorkItem[];
}
