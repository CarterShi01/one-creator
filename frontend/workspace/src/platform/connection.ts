/**
 * This computer's connection to its host (the desktop client only).
 *
 * The application keeps one connection: which host it uses, whether this
 * computer is allowed in, and whether the host answers. The page reads it and
 * asks for the few actions that belong to the connection; the credential and
 * the runtime process never reach the page.
 */
export interface HostConnection {
  /** `local`: the host runs on this computer; `remote`: on another computer or server. Null before any choice. */
  readonly placement: "local" | "remote" | null;
  /** The host's origin, e.g. `https://oc.example.cloud`. */
  readonly endpoint: string | null;
  /** The runtime answer: ready, offline, stopped, authorization-required, error… */
  readonly phase: string;
  /** This computer's authorization at that host. */
  readonly authorization: "signed_in" | "signed_out" | "waiting" | "unavailable" | "unknown";
  /** The account this computer signed in as, when the host says so. */
  readonly account: string | null;
  /** Whether this application and the host speak the same contract; null while unknown. */
  readonly compatible: boolean | null;
  readonly incompatibility: string | null;
  /** The OC version the host reports, when known. */
  readonly hostVersion: string | null;
  /** When this state was read. */
  readonly checkedAt: string;
}

export interface ConnectionBridge {
  read(): Promise<HostConnection>;
  observe(listener: (connection: HostConnection) => void): () => void;
  /** Ask the host again to allow this computer (opens the browser). */
  reauthorize(): Promise<HostConnection>;
  /** Revoke this computer's credential at the host; the connection target stays. */
  signOut(): Promise<HostConnection>;
  /** This computer stops pointing at the host; nothing on the host changes. Opens the first-run screen. */
  disconnect(): Promise<void>;
  /** Start or stop the OC on this computer (local placement only). */
  start(): Promise<HostConnection>;
  stop(): Promise<HostConnection>;
  /** Clean this application's connection settings before it is uninstalled; data stays. */
  prepareUninstall(): Promise<{ readonly safe: boolean; readonly message: string }>;
  /** Redacted facts for support: no cookie, token, code, file content or typed text. */
  supportText(): Promise<string>;
}
