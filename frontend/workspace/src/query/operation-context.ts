import { QueryCache, type Query, type QueryFunction } from "@tanstack/react-query";
import { currentNavigationOperationId, currentOperationId, recordDiagnostic, withOperation } from "../platform/diagnostics";
import { updateConnectionState } from "./connection-state";

export function createOperationQueryCache(): QueryCache {
  const cache = new QueryCache();
  const functions = new WeakMap<Query, { source: QueryFunction; wrapped: QueryFunction; operationId: string | null }>();
  const navigation = new WeakMap<Query, { seen: string | null; pending: string | null }>();
  cache.subscribe((event) => {
    const query = event.query;
    if (event.type === "updated" && event.action.type === "error") {
      const error = query.state.error;
      const status = error && typeof error === "object" && "status" in error ? error.status : null;
      recordDiagnostic("error", {
        event: "query-failed", error: error instanceof Error ? error.name : "Error",
        resource: typeof query.queryKey[0] === "string" ? query.queryKey[0] : undefined,
      }, functions.get(query)?.operationId ?? null);
      if (status === 401 || status === 403 || status === 409) query.setState({ data: undefined, dataUpdatedAt: 0 });
      else if (query.state.data !== undefined) updateConnectionState({ stale: true });
    }
    if (event.type === "updated" && event.action.type === "success") {
      updateConnectionState({ stale: cache.getAll().some((entry) => entry.state.status === "error" && entry.state.data !== undefined) });
    }
    if (event.type === "observerAdded") {
      const id = currentNavigationOperationId();
      const entry = { seen: id, pending: id };
      navigation.set(query, entry);
      queueMicrotask(() => { if (navigation.get(query) === entry) entry.pending = null; });
    }
    if (event.type !== "updated" || event.action.type !== "fetch") return;
    const prior = functions.get(query);
    const source = prior && prior.wrapped === query.options.queryFn ? prior.source : query.options.queryFn;
    if (typeof source !== "function") return;
    const route = currentNavigationOperationId();
    const entry = navigation.get(query);
    const id = currentOperationId() ?? entry?.pending ?? (entry?.seen !== route ? route : null);
    navigation.set(query, { seen: route, pending: null });
    const wrapped: QueryFunction = (context) => withOperation(id, () => source(context));
    functions.set(query, { source, wrapped, operationId: id });
    query.setOptions({ ...query.options, queryFn: wrapped });
  });
  return cache;
}
