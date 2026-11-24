import { dehydrate, hydrate, type DehydrateOptions, type QueryClient } from "@tanstack/react-query";
import {
  persistQueryClientRestore, persistQueryClientSubscribe, type PersistedClient, type Persister,
} from "@tanstack/query-persist-client-core";
import {
  isPersistedClient, persistedIdentity, sameCacheIdentity,
  type QueryCacheBootstrap, type QueryCacheEvent, type QueryCacheIdentity, type QueryPersistenceBridge,
} from "../platform/query-persistence";
import { changeRequestContext, setRequestAccount, setRequestConnectionEpoch, setRequestGuard } from "../platform/request-context";
import { recordDiagnostic } from "../platform/diagnostics";
import { connectionState, updateConnectionState } from "./connection-state";
import { clearPrivateViewStorage } from "../state/persistence/storage";

// v2 retires caches written by Clients that could persist an unavailable
// Project authority as a successful empty index. Account, device and center
// placement live outside this derived cache and remain untouched on upgrade.
export const QUERY_CACHE_VERSION = "oc.workspace-query/2";
const problem = "离线缓存暂不可用，联网内容仍可使用。";
let clearCurrent: (() => Promise<void>) | null = null;
let stopCurrent: (() => void) | null = null;
let flushCurrent: (() => Promise<void>) | null = null;
let clearBrowserCurrent: (() => Promise<boolean>) | null = null;
let activeIdentity: QueryCacheIdentity | null = null;
export function currentCacheIdentity(): QueryCacheIdentity | null { return activeIdentity; }

export async function clearQueryPersistence(): Promise<void> {
  if (clearCurrent) await clearCurrent();
}
export async function flushQueryPersistence(): Promise<void> { await flushCurrent?.(); }
export async function clearBrowserQueryPersistence(): Promise<boolean> { return clearBrowserCurrent ? clearBrowserCurrent() : true; }

function fencePrivateQueries(client: QueryClient, account: string | null): void {
  updateConnectionState({ identityVerified: false, transitioning: true });
  changeRequestContext(account);
  clearPrivateViewStorage();
  void client.cancelQueries();
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
}

export async function invalidateClientIdentity(client: QueryClient): Promise<void> {
  fencePrivateQueries(client, null);
  try { await clearQueryPersistence(); }
  catch {
    updateConnectionState({ cacheError: problem });
    recordDiagnostic("error", { event: "cache-error", error: "Error" }, null);
  }
  await client.invalidateQueries({ queryKey: ["deployment-probe", "principal"] });
}

export async function initializeQueryPersistence(
  client: QueryClient, storage: QueryPersistenceBridge | null, server: string | null = null,
): Promise<() => void> {
  stopCurrent?.();
  activeIdentity = null;
  if (!storage) { clearCurrent = null; stopCurrent = null; flushCurrent = null; clearBrowserCurrent = null; return () => {}; }
  let state: QueryCacheBootstrap = { epoch: 0, identity: null, error: null, client: null };
  let applying = false;
  let blocked = false;
  let changedDuringRestore = false;
  let hint = storage.identityHint?.() ?? null;
  let refreshPending = false;
  const persistedHashes = new Set<string>();
  const deniedHashes = new Set<string>();
  let verifiedIdentity: QueryCacheIdentity | null = null;
  const rememberHashes = (snapshot: PersistedClient | null) => {
    if (snapshot && isPersistedClient(snapshot)) {
      for (const query of snapshot.clientState.queries) persistedHashes.add(query.queryHash);
    }
  };
  const options: DehydrateOptions = {
    shouldDehydrateMutation: () => false,
    shouldDehydrateQuery: (query) =>
      connectionState().compatible && query.state.status === "success" && query.meta?.optimistic !== true
      && (client.isMutating() === 0 || query.queryKey[0] === "deployment-probe"),
  };
  const failure = () => {
    updateConnectionState({ cacheError: problem });
    recordDiagnostic("error", { event: "cache-error", error: "Error" }, null);
  };
  const forget = (account: string | null) => {
    blocked = true;
    applying = true;
    try {
      fencePrivateQueries(client, account);
    } finally { applying = false; }
    if (!refreshPending && client.getQueryCache().find({ queryKey: ["deployment-probe", "principal"] })) {
      refreshPending = true;
      queueMicrotask(() => {
        refreshPending = false;
        void client.invalidateQueries({ queryKey: ["deployment-probe", "principal"] });
      });
    }
  };
  const stopStorage = storage.observe((event: QueryCacheEvent) => {
    if (event.epoch < state.epoch) return;
    const previous = state.identity;
    changedDuringRestore = true;
    hint = storage.identityHint?.() ?? null;
    state = event;
    activeIdentity = event.identity;
    if (event.kind === "clear") persistedHashes.clear();
    if (event.identity && !sameCacheIdentity(verifiedIdentity, event.identity)) {
      deniedHashes.clear();
      verifiedIdentity = event.identity;
    }
    if (event.kind === "update") rememberHashes(event.client);
    setRequestConnectionEpoch(server === null ? event.epoch : null);
    updateConnectionState({ cacheError: event.error });
    if (event.kind === "clear" || (event.kind === "scope" && previous && !sameCacheIdentity(previous, event.identity))) {
      forget(event.identity?.account ?? null);
    } else setRequestAccount(event.identity?.account ?? null);
    if (event.kind === "update" && !event.local && event.client && sameCacheIdentity(previous, event.identity)) {
      if (!isPersistedClient(event.client)) { failure(); return; }
      applying = true;
      try { hydrate(client, event.client.clientState); }
      catch { failure(); }
      finally { applying = false; }
    }
  });
  const stopPrincipal = client.getQueryCache().subscribe((event) => {
    if (event.type === "updated" && event.action.type === "success") deniedHashes.delete(event.query.queryHash);
    if (!applying && event.type === "updated" && event.action.type === "error") {
      const error = event.query.state.error;
      const status = error && typeof error === "object" && "status" in error ? error.status : null;
      const hash = event.query.queryHash;
      if ((status === 401 || status === 403) && persistedHashes.has(hash) && !deniedHashes.has(hash)) {
        deniedHashes.add(hash);
        persistedHashes.clear();
        blocked = true;
        updateConnectionState({ identityVerified: false, transitioning: true });
        void storage.clear().catch(() => { forget(null); failure(); });
      }
    }
    if (!applying && event.type === "updated" && event.action.type === "success"
        && event.query.queryKey[0] === "deployment-probe" && event.query.queryKey[1] === "principal") {
      blocked = false;
      updateConnectionState({ identityVerified: true, transitioning: false });
    }
  });
  try {
    const restored = await storage.restore();
    if (!changedDuringRestore || restored.epoch >= state.epoch) state = restored;
    activeIdentity = state.identity;
    verifiedIdentity = state.identity;
    rememberHashes(state.client);
    setRequestConnectionEpoch(server === null ? state.epoch : null);
    updateConnectionState({ cacheError: state.error });
    if (state.client) updateConnectionState({ identityVerified: false });
    client.setDefaultOptions({
      ...client.getDefaultOptions(),
      queries: { ...client.getDefaultOptions().queries, gcTime: Infinity },
    });
    setRequestAccount(state.identity?.account ?? null);
    hint = storage.identityHint?.() ?? null;
    setRequestGuard(storage.identityHint ? () => {
      const current = storage.identityHint!();
      if (current !== hint) {
        const establishing = state.identity === null && hint === null
          && client.getQueryData(["deployment-probe", "principal"]) === undefined;
        hint = current;
        if (establishing) return;
        forget(null);
        void storage.clear().catch(failure);
      }
    } : null);
    const persister: Persister = {
      restoreClient: () => {
        if (state.client && !isPersistedClient(state.client)) throw new TypeError("离线缓存格式无效。");
        return state.client ? {
          ...state.client,
          clientState: { mutations: [], queries: state.client.clientState.queries.map((query) => ({
            ...query, state: { ...query.state, dataUpdatedAt: 0 },
          })) },
        } : undefined;
      },
      removeClient: () => storage.clear(),
      persistClient: async (snapshot: PersistedClient) => {
        if (applying || blocked) return;
        const origin = state.identity?.server ?? server;
        if (!origin) return;
        const identity = persistedIdentity(snapshot, origin);
        if (!identity) return;
        try {
          if (state.identity && !sameCacheIdentity(state.identity, identity)) {
            if (server === null) {
              recordDiagnostic("error", { event: "scope-changed" }, null);
              return;
            }
            forget(identity.account);
            await storage.clear();
            snapshot = { ...snapshot, clientState: dehydrate(client, options) };
            blocked = false;
          }
          const epoch = state.epoch;
          if (await storage.persist(snapshot, epoch) && epoch === state.epoch) {
            rememberHashes(snapshot);
            updateConnectionState({ cacheError: null });
          }
        } catch { failure(); }
      },
    };
    applying = true;
    try { await persistQueryClientRestore({ queryClient: client, persister, buster: QUERY_CACHE_VERSION, maxAge: Infinity }); }
    finally { applying = false; }
    const stopPersistence = persistQueryClientSubscribe({ queryClient: client, persister, buster: QUERY_CACHE_VERSION, dehydrateOptions: options });
    flushCurrent = async () => { await persister.persistClient({ buster: QUERY_CACHE_VERSION, timestamp: Date.now(), clientState: dehydrate(client, options) }); };
    clearBrowserCurrent = storage.identityHint ? async () => {
      const previous = storage.identityHint!();
      try { await storage.clear(); } catch { failure(); }
      if (previous !== storage.identityHint!()) {
        recordDiagnostic("error", { event: "scope-changed" }, null);
        updateConnectionState({ cacheError: "账号已改变，已取消这次退出，请检查当前账号。" });
        return false;
      }
      return true;
    } : null;
    clearCurrent = () => storage.clear();
    const stop = () => { stopPersistence(); stopPrincipal(); stopStorage(); setRequestGuard(null); flushCurrent = null; clearBrowserCurrent = null; };
    stopCurrent = stop;
    return stop;
  } catch {
    failure();
    stopPrincipal();
    stopStorage();
    clearCurrent = () => storage.clear();
    stopCurrent = null;
    return () => {};
  }
}
