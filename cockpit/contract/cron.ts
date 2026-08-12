import type { CronJobProjection } from "./board.js";

/**
 * The on-demand contract for scheduled jobs — the half not covered by the
 * snapshot.
 *
 * The snapshot projection is a standing, metadata-only list: name, cadence,
 * status, next/last run. This file is what gets fetched only once a job is
 * opened: its body, run history, single-run output, and the closed set of
 * write actions.
 *
 * Why the body cannot enter the snapshot: the snapshot is standing and
 * reachable by every consumer, while a scheduled job's prompt is an
 * instruction fed to an agent on a timer with no human in the loop. Putting
 * it in the snapshot would mean a free-text agent instruction sitting
 * persistently in a publicly exposed panel's memory. So the body only ever
 * appears on the on-demand path, used transiently — the same discipline
 * applied to a board card's body, its sole exit elsewhere in the contract.
 *
 * Contract fields must never be changed unilaterally in this repo — any
 * change requires aligning with the private side first, where the
 * corresponding module is a constructive allowlist: nothing exists there
 * unless explicitly picked.
 */

export type { CronJobProjection };

/** Token/cost metadata. Every field is optional — an unparseable value
 omits the key entirely, never filled with 0 to fake a known value. */
export interface CronRunUsage {
  model?: string;
  provider?: string;
  estimated_cost_usd?: number;
  duration_seconds?: number;
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
}

/** A run's list entry, no body included, since a list renders dozens of these at once. */
export interface CronRunSummary {
  filename: string;
  size: number;
  /** Epoch seconds as a float; the frontend converts it to a Date itself. */
  modified: number;
  usage: CronRunUsage;
}

export interface CronRunPage {
  job_id: string;
  runs: CronRunSummary[];
  total: number;
  offset: number;
}

/** The full output of a single run. */
export interface CronRunDetail {
  job_id: string;
  filename: string;
  content: string;
  snippet: string;
  usage: CronRunUsage;
}

/**
 * A job's on-demand detail, adding only the prompt and script body fields
 * on top of the snapshot projection.
 *
 * Deliberately omits a working-directory field: that is the private-side
 * host's absolute path, a topology detail, not state — leaking it exposes
 * directory layout, usernames, and deployment structure, useless to the
 * founder and ready-made reconnaissance for an attacker.
 */
export interface CronJobDetail {
  id: string;
  name: string;
  schedule: string;
  schedule_display: string | null;
  enabled: boolean;
  state: string | null;
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null;
  last_error: string | null;
  profile: string | null;
  model: string | null;
  provider: string | null;
  deliver: string | null;
  skills: string[];
  no_agent: boolean;
  prompt: string | null;
  script: string | null;
}

/**
 * The current process's own running state.
 *
 * Named running_here rather than running deliberately: this only knows
 * about runs started by this private-side process itself — a run
 * triggered by the scheduler or the external webui is invisible to it. The
 * UI must never present running_here: false as "this job is not running."
 */
export interface CronRunningStatus {
  job_id: string;
  running_here: boolean;
  elapsed: number;
}

/** The closed set of updatable fields, aligned with the private side's own
 updatable set — a change requires editing both sides. */
export interface CronUpdatableFields {
  name?: string;
  prompt?: string;
  schedule?: string;
  deliver?: string;
  skills?: string[];
  /** An empty string clears an override, a different thing from omitting the field. */
  model?: string;
  provider?: string;
  enabled?: boolean;
}

/**
 * The closed set of write actions. Enumerated rather than passed through —
 * the panel recognizes only these actions and their declared keys, and an
 * unknown key is rejected with a 400 before it ever reaches the private
 * side for judgment.
 */
export type CronActionRequest =
  | {
      action: "cron.create";
      prompt: string;
      schedule: string;
      name?: string;
      deliver?: string;
      skills?: string[];
      model?: string;
      provider?: string;
    }
  | { action: "cron.update"; job_id: string; updates: CronUpdatableFields }
  | { action: "cron.delete"; job_id: string }
  | { action: "cron.pause"; job_id: string; reason?: string }
  | { action: "cron.resume"; job_id: string }
  | { action: "cron.run"; job_id: string };

export const CRON_ACTIONS = [
  "cron.create", "cron.update", "cron.delete", "cron.pause", "cron.resume", "cron.run",
] as const;

export type CronAction = (typeof CRON_ACTIONS)[number];
