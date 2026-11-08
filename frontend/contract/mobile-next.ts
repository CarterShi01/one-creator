/** Small, read-only projections used by the Mobile Next terminal. */
export interface MobileNextSource {
  readonly availability: "available" | "partial" | "unavailable";
  readonly detail?: string;
}

export interface MobileNextWorkItem {
  readonly project: string;
  /** The canonical root Task, even when the active session belongs to a child Task. */
  readonly root_task_id: string;
  readonly title: string;
  readonly status: "running" | "blocked" | "waiting_human" | "active";
  readonly machine: string | null;
  readonly agent: string | null;
  readonly updated_at: string | null;
  readonly active_task_ids: readonly string[];
}

export interface MobileNextWorkPage {
  readonly schema_version: "oc.mobile-next-work/1";
  readonly observed_at: string;
  readonly partial: boolean;
  readonly sources: {
    readonly runtime: MobileNextSource;
    readonly task_graph: MobileNextSource;
  };
  readonly items: readonly MobileNextWorkItem[];
}
