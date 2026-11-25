/**
 * What OC keeps about one Agent: its sessions and its self-description.
 *
 * A session is one Reconciliation run read as a person sees it (「会话」,
 * archived = 「归档」). OC stores a title, a one-line summary and what the
 * session produced, never the transcript. A session the Agent recorded after
 * writing in a live conversation is 「已归档」 at once and has no plan. The self-description is one page in
 * the space folder that the Agent writes about itself: what it can do
 * (「会什么」) and what it is connected to (「连着什么」).
 */

/** discovered = 「待归档」; pending = 「待你批准」; terminal states follow. */
export type AgentSessionStatus = "discovered" | "pending" | "archived" | "not_archived";

export interface AgentSessionAgent {
  readonly client_id: string;
  readonly label: string;
  readonly kind: string;
  /** Same key the Agent roster gives a connection (`connection-<hex>`). */
  readonly agent_key: string;
}

export interface AgentSessionOutput {
  readonly kind: "page" | "team_draft" | "task";
  /** A Project page ref, the Team draft id once it exists, or a Task id. */
  readonly ref: string | null;
  readonly title: string | null;
  readonly state: "planned" | "written";
}

export interface AgentSession {
  /** The Reconciliation run ref (`rrun_…`); decisions go to /v1/reconciliation/decision. */
  readonly session_ref: string;
  readonly title: string;
  readonly session_at: string;
  /** Absent for sessions a person uploaded or older runs. */
  readonly agent: AgentSessionAgent | null;
  /** Project slug. */
  readonly project: string | null;
  readonly summary: string;
  readonly outputs: readonly AgentSessionOutput[];
  readonly status: AgentSessionStatus;
  readonly status_label: "待归档" | "待你批准" | "已归档" | "不归档";
  /** When this source was most recently seen in an explicit Agent scan. */
  readonly scanned_at: string | null;
  /** The raw run state, for the detail (e.g. failed_retriable needs a resume). */
  readonly state: string;
  readonly plan_digest: string | null;
  readonly allowed_decisions: readonly string[];
  readonly created_at: string;
  readonly updated_at: string;
}

export interface AgentSessionPage {
  readonly schema_version: "oc.agent-sessions/1";
  readonly client_id: string | null;
  readonly agent_key: string | null;
  readonly count: number;
  /** A successful scan, including one that found no Sessions. */
  readonly last_scan_at: string | null;
  readonly sessions: readonly AgentSession[];
}

export interface AgentSelfDescription {
  readonly schema_version: "oc.agent-self-description/1";
  readonly client_id: string;
  readonly agent_key: string;
  /** Space-relative path, `agents/<agent_key>/self.md`. */
  readonly path: string;
  readonly exists: boolean;
  /** The whole page as Markdown. */
  readonly text: string;
  /** 「会什么」 */
  readonly skills: string;
  /** 「连着什么」 */
  readonly connections: string;
  readonly etag: string | null;
  readonly modified_at: string | null;
}
