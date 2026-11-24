import type { AuthState, ConnectionState, RuntimeResult, ServerCompatibility } from "../native";

/**
 * Four separate answers to "where is this person in getting started?".
 *
 * Who they are, whose the OC is, whether this computer may use it and whether
 * an Agent is connected are four different authorizations. One vague
 * "unconfigured" cannot describe them, so support and tests read each on its
 * own. None of them contains an address, a code, an account or a credential.
 */
export interface OnboardingPhases {
  /** The person's identity as proven to the connected OC by a device exchange. */
  readonly accountPhase: "unknown" | "browser_auth_pending" | "authenticated" | "cancelled" | "expired" | "failed";
  /** The OC on this computer, or `remote` for an OC that runs elsewhere. */
  readonly instancePhase: "not_created" | "preparing" | "ready_unclaimed" | "claim_pending" | "ready" | "stopped" | "needs_attention" | "remote";
  readonly devicePhase: "unconfigured" | "target_selected" | "server_verified" | "browser_authorization_pending" | "credential_stored" | "connected";
  readonly agentPhase: "unknown" | "none_connected" | "connected";
}

export function onboardingPhases(input: {
  readonly state: ConnectionState | null;
  readonly auth: AuthState | null;
  readonly compatibility: ServerCompatibility | null;
  readonly connectedAgents: number | null;
  readonly creating?: boolean;
}): OnboardingPhases {
  const { state, auth, compatibility, connectedAgents } = input;
  const configured = Boolean(state?.mode);
  const reachable = state?.phase === "ready";
  const signedIn = auth?.phase === "signed_in";
  const waiting = auth?.phase === "waiting";
  const accountPhase: OnboardingPhases["accountPhase"] = signedIn ? "authenticated"
    : waiting ? "browser_auth_pending"
      : auth?.failure === "cancelled" || auth?.failure === "access_denied" ? "cancelled"
        : auth?.failure === "timeout" ? "expired"
          : auth?.failure && !["superseded", "connection_changed"].includes(auth.failure) ? "failed" : "unknown";
  const instancePhase: OnboardingPhases["instancePhase"] = state?.mode === "join" ? "remote"
    : !configured ? (input.creating ? "preparing" : "not_created")
      : state?.phase === "authorization-required" ? (state.authorization?.verificationUrl ? "claim_pending" : "ready_unclaimed")
        : state?.phase === "ready" ? "ready"
          : state?.phase === "stopped" ? "stopped"
            : state?.phase === "offline" ? "preparing" : "needs_attention";
  const devicePhase: OnboardingPhases["devicePhase"] = !configured ? "unconfigured"
    : signedIn ? (reachable && compatibility?.compatible === true ? "connected" : "credential_stored")
      : waiting ? "browser_authorization_pending"
        : reachable && compatibility?.compatible === true ? "server_verified" : "target_selected";
  const agentPhase: OnboardingPhases["agentPhase"] = connectedAgents === null ? "unknown"
    : connectedAgents > 0 ? "connected" : "none_connected";
  return { accountPhase, instancePhase, devicePhase, agentPhase };
}

/** The last runtime answer without the one-time claim code its link carries. */
export function redactedState(result: RuntimeResult): unknown {
  return JSON.parse(JSON.stringify(result, (key, value: unknown) => (
    key === "verificationUrl" && typeof value === "string" ? value.replace(/#.*$/, "#…") : value
  )));
}

/** Set once this installation finished getting started; a per-installation convenience only. */
export const ONBOARDED_KEY = "oc.client.first-run.done";

/** After a disconnect or an uninstall preparation, the next visit starts from the first-run screen. */
export function forgetOnboarded(): void {
  try { window.localStorage.removeItem(ONBOARDED_KEY); } catch { /* nothing was remembered */ }
}
