import type { ShareRecord } from "../../contract/sharing.js";

export const SHARING_STATE_SCHEMA = "oc.sharing-state/1";
export const SHARING_NONCES_MAX = 100_000;
/** How long a revoked or expired share's envelope is kept before it is dropped. */
export const SHARING_TERMINAL_RETENTION_DAYS = 30;

/** When a share stopped being downloadable, or null while it still is. */
export function shareTerminalAt(item: ShareRecord, now: number): number | null {
  const expires = Date.parse(item.expires_at);
  const revoked = item.revoked_at === null ? null : Date.parse(item.revoked_at);
  if (revoked !== null) return Math.min(revoked, expires);
  return expires <= now ? expires : null;
}

export interface StoredShare {
  readonly item: ShareRecord;
  readonly content_digest: string;
}

export interface SharingNonce {
  readonly digest: string;
  readonly expires_at: number;
}

export interface SharingState {
  readonly schema: typeof SHARING_STATE_SCHEMA;
  readonly revision: number;
  readonly shares: readonly StoredShare[];
  readonly nonces: readonly SharingNonce[];
}

export interface MutableSharingState {
  schema: typeof SHARING_STATE_SCHEMA;
  revision: number;
  shares: StoredShare[];
  nonces: SharingNonce[];
}

export interface SharingPackages {
  read(shareId: string): Buffer;
}

export interface WritableSharingPackages extends SharingPackages {
  write(shareId: string, value: Buffer): void;
}

export interface SharingRepository {
  inspect<Result>(reader: (state: SharingState, packages: SharingPackages) => Result): Result;
  update<Result>(
    mutation: (state: MutableSharingState, packages: WritableSharingPackages) => Result,
  ): Result;
}
