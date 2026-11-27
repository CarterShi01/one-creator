export type RemoteAvailability = "normal" | "partial" | "unavailable" | "stale";

export type RemoteState<T> =
  | { readonly availability: "normal"; readonly data: T }
  | { readonly availability: "partial"; readonly data: T; readonly missing: readonly string[] }
  | { readonly availability: "stale"; readonly data: T; readonly observedAt: string }
  | { readonly availability: "unavailable"; readonly reason: string; readonly retryable: boolean };

export type ApiErrorKind = "authentication" | "authorization" | "not-found" | "conflict" | "validation" | "network" | "server";

export class CockpitApiError extends Error {
  // Explicit fields (not parameter properties) keep this module loadable by
  // Node's type stripping in the views-layer unit tests.
  readonly status: number;
  readonly kind: ApiErrorKind;
  readonly retryable: boolean;
  readonly details?: Readonly<Record<string, unknown>>;

  constructor(status: number, kind: ApiErrorKind, message: string, retryable: boolean, details?: Readonly<Record<string, unknown>>) {
    super(message);
    this.name = "CockpitApiError";
    this.status = status;
    this.kind = kind;
    this.retryable = retryable;
    if (details !== undefined) this.details = details;
  }
}

export function apiErrorKind(status: number): ApiErrorKind {
  if (status === 401) return "authentication";
  if (status === 403) return "authorization";
  if (status === 404 || status === 410) return "not-found";
  if (status === 409) return "conflict";
  if (status === 400 || status === 422) return "validation";
  return "server";
}

export interface MutationReceipt<T = unknown> {
  readonly receiptId: string;
  readonly acceptedAt: string;
  readonly status: "accepted" | "completed" | "rejected";
  readonly result?: T;
}
