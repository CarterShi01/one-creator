/**
 * Stage log for the official sign-in and for the upstream it depends on.
 *
 * A browser only ever sees `cancelled`, `sign_in_expired` or `sign_in_failed`.
 * This log is what tells an operator *where* a sign-in stopped. One line is
 * one JSON document on stdout.
 *
 * Never logged: authorization codes, PKCE verifiers, the OAuth state, session
 * tokens, cookies, e-mail addresses, the preview code or the WorkOS API key.
 * A flow is identified by a one-way digest of its state, so the begin and the
 * callback of the same sign-in can be matched without the state being usable.
 */

import { createHash } from "node:crypto";

export const AUTH_STAGES = [
  "provider_authorization",
  "state_validation",
  "code_exchange_network",
  "code_exchange_response",
  "identity_validation",
  "home_account_persist",
  "cookie_issue",
  "redirect_complete",
] as const;

export type AuthStage = typeof AUTH_STAGES[number];
export type UpstreamStatusClass = "2xx" | "3xx" | "4xx" | "5xx" | "network" | "timeout" | null;

export interface AuthStageEvent {
  readonly event: "official_sign_in" | "identity_upstream";
  readonly flow_id: string | null;
  readonly request_id: string | null;
  readonly stage: AuthStage | "begin" | "probe";
  readonly result: "ok" | "failed";
  readonly public_error_code: string | null;
  readonly upstream_status_class: UpstreamStatusClass;
  readonly duration_ms: number;
  readonly timestamp: string;
}

export type AuthStageSink = (event: AuthStageEvent) => void;

/** A failure that knows the stage it happened in; its message is never shown to a browser. */
export class IdentityStageError extends Error {
  constructor(
    readonly stage: AuthStage,
    code: string,
    readonly upstreamStatusClass: UpstreamStatusClass = null,
  ) {
    super(code);
    this.name = "IdentityStageError";
  }
}

/** Stable, non-reversible id of one sign-in flow. */
export function flowIdOf(state: string | null | undefined): string | null {
  if (!state) return null;
  return createHash("sha256").update("contextoctopus.sign-in-flow/1\0").update(state).digest("hex").slice(0, 16);
}

export function statusClassOf(status: number): UpstreamStatusClass {
  if (status >= 200 && status < 300) return "2xx";
  if (status >= 300 && status < 400) return "3xx";
  if (status >= 400 && status < 500) return "4xx";
  return "5xx";
}

const SAFE_CODE = /^[a-z][a-z0-9_]{0,63}$/;

export function stageEvent(input: {
  readonly event: AuthStageEvent["event"];
  readonly flowId?: string | null;
  readonly requestId?: string | null;
  readonly stage: AuthStageEvent["stage"];
  readonly result: AuthStageEvent["result"];
  readonly publicErrorCode?: string | null;
  readonly upstreamStatusClass?: UpstreamStatusClass;
  readonly durationMs: number;
  readonly now?: number;
}): AuthStageEvent {
  const code = input.publicErrorCode ?? null;
  return {
    event: input.event,
    flow_id: input.flowId && /^[a-f0-9]{16}$/.test(input.flowId) ? input.flowId : null,
    request_id: input.requestId && /^[A-Za-z0-9-]{8,64}$/.test(input.requestId) ? input.requestId : null,
    stage: input.stage,
    result: input.result,
    // Only a bounded code from this service is recorded, never provider text.
    public_error_code: code && SAFE_CODE.test(code) ? code : code ? "unclassified" : null,
    upstream_status_class: input.upstreamStatusClass ?? null,
    duration_ms: Math.max(0, Math.round(input.durationMs)),
    timestamp: new Date(input.now ?? Date.now()).toISOString(),
  };
}

export const stdoutAuthLog: AuthStageSink = (event) => {
  console.log(JSON.stringify(event));
};
