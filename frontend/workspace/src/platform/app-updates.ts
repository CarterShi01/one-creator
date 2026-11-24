/**
 * Updating this OC application (Windows and macOS only).
 *
 * The main process picks the updater for this build's release channel; the page
 * sees one state and one set of actions. This never updates a host on someone's
 * server: that host keeps itself up to date (主机 › 概览).
 */
export type AppUpdatePhase = "unsupported" | "idle" | "checking" | "up-to-date"
  | "available" | "downloading" | "downloaded" | "installing" | "error";

export interface AppUpdateState {
  readonly phase: AppUpdatePhase;
  readonly currentVersion: string;
  readonly availableVersion: string | null;
  readonly channel: string | null;
  readonly releaseNotes: readonly string[];
  readonly progress: number;
  /** Installing is allowed: the download was verified and a way back exists. */
  readonly rollbackReady: boolean;
  readonly rollbackIssue: string | null;
  readonly lastUpdate: {
    readonly status: "started" | "accepted" | "rolled-back" | "interrupted" | "rollback-failed" | "failed";
    readonly observedAt: string;
    readonly candidateVersion: string;
    readonly rollbackVersion: string;
    readonly failure: string | null;
  } | null;
  readonly error: string | null;
  /** A plain statement that is not an error, e.g. that this release has no installer for this system yet. */
  readonly notice?: string | null;
  /** Windows reports Authenticode status; macOS reports NotSigned, AdHoc or DeveloperID:<team>. */
  readonly signature?: string;
}

export interface AppUpdateBridge {
  status(): Promise<AppUpdateState>;
  check(): Promise<AppUpdateState>;
  download(): Promise<AppUpdateState>;
  /** The main process asks the person first; the answer is the new state either way. */
  install(): Promise<AppUpdateState>;
  observe(listener: (state: AppUpdateState) => void): () => void;
}

/** A downloaded, verified update that waits for a restart: what the bottom-left mark shows. */
export function appUpdateReady(state: AppUpdateState | null | undefined): boolean {
  return state?.phase === "downloaded";
}
