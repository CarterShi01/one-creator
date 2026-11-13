import type { PersistedClient } from "@tanstack/query-persist-client-core";

export interface QueryCacheIdentity {
  readonly server: string;
  readonly account: string;
  readonly revision: string;
}
export interface QueryCacheState {
  readonly epoch: number;
  readonly identity: QueryCacheIdentity | null;
  readonly error: string | null;
}
export interface QueryCacheBootstrap extends QueryCacheState { readonly client: PersistedClient | null; }
export interface QueryCacheEvent extends QueryCacheBootstrap {
  readonly kind: "scope" | "clear" | "update" | "error";
  readonly local?: boolean;
}
export interface QueryPersistenceBridge {
  readonly identityHint?: () => string | null;
  restore(): Promise<QueryCacheBootstrap>;
  persist(client: PersistedClient, epoch: number): Promise<boolean>;
  clear(): Promise<void>;
  observe(listener: (event: QueryCacheEvent) => void): () => void;
}

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function isPersistedClient(value: unknown): value is PersistedClient {
  if (!record(value) || typeof value.buster !== "string" || typeof value.timestamp !== "number"
      || !Number.isFinite(value.timestamp) || !record(value.clientState)
      || !Array.isArray(value.clientState.queries) || !Array.isArray(value.clientState.mutations)
      || value.clientState.mutations.length !== 0) return false;
  return value.clientState.queries.every((query: unknown) => record(query) && Array.isArray(query.queryKey)
    && typeof query.queryHash === "string" && record(query.state) && query.state.status === "success"
    && typeof query.state.dataUpdatedAt === "number" && Number.isFinite(query.state.dataUpdatedAt));
}

export function persistedIdentity(client: PersistedClient, server: string): QueryCacheIdentity | null {
  const principal = client.clientState.queries.find((query) =>
    query.queryKey[0] === "deployment-probe" && query.queryKey[1] === "principal")?.state.data;
  if (!record(principal)) return null;
  if (!record(principal.principal) || typeof principal.principal.id !== "string") {
    return principal.login_required === false ? { server, account: "public", revision: "0" } : null;
  }
  const actor = principal.principal;
  const account = principal.principal.id;
  return {
    server, account,
    revision: `${actor.kind ?? "account"}:${actor.permission_revision ?? 0}:${actor.access_revision ?? 0}`,
  };
}

export function sameCacheIdentity(a: QueryCacheIdentity | null, b: QueryCacheIdentity | null): boolean {
  return a?.server === b?.server && a?.account === b?.account && a?.revision === b?.revision;
}

export function mergePersistedQueries(previous: PersistedClient | null, incoming: PersistedClient): PersistedClient {
  if (!previous || previous.buster !== incoming.buster) return incoming;
  const queries = new Map(previous.clientState.queries.map((query) => [query.queryHash, query]));
  for (const query of incoming.clientState.queries) {
    const prior = queries.get(query.queryHash);
    if (!prior || query.state.dataUpdatedAt >= prior.state.dataUpdatedAt) queries.set(query.queryHash, query);
  }
  return { ...incoming, clientState: { mutations: [], queries: [...queries.values()] } };
}
