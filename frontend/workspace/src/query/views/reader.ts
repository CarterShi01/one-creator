/**
 * The narrow OC App access used by the views layer.
 *
 * These functions used to run inside the retired Node Panel. They now run in
 * the browser/client and receive an `OcReader` explicitly, which keeps every
 * composition pure and unit-testable (tests pass a fake reader).
 *
 * Semantics preserved from Panel's `fetchOcApp` / `postOcApp`:
 * - `get` resolves `null` on HTTP 404 and rejects with an error carrying
 *   `status` for any other non-2xx answer.
 * - `post` rejects on any non-2xx answer.
 * - `account` is the `/v1/account/*` request helper (Panel `accountRequest`).
 */
import { CockpitApiError, apiErrorKind } from "@frontend/frontend-core/remote-state";

export interface OcReader {
  get(path: string, signal?: AbortSignal): Promise<unknown>;
  post(path: string, body: Record<string, unknown>): Promise<unknown>;
  account(path: string, method: "GET" | "POST" | "DELETE", body?: Record<string, unknown>): Promise<Record<string, unknown>>;
}

/** A local rejection with the same status/code a Panel route used to answer. */
export function rejected(status: number, code: string, detail?: string): CockpitApiError {
  return new CockpitApiError(status, apiErrorKind(status), detail ? `${code}: ${detail}` : code,
    status === 408 || status === 429 || status >= 500);
}

export function statusOf(error: unknown): number | undefined {
  const status = (error as { status?: unknown } | null)?.status;
  return typeof status === "number" ? status : undefined;
}

export type Row = Record<string, unknown>;

export function record(value: unknown): Row {
  return value != null && typeof value === "object" && !Array.isArray(value) ? value as Row : {};
}
