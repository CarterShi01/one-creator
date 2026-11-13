import type { QueryClient, QueryFilters, QueryKey } from "@tanstack/react-query";

export interface OptimisticSnapshot {
  readonly key: QueryKey;
  current(): boolean;
  rollback(): void;
}
export interface OptimisticUpdate<TVariables> {
  readonly filters: QueryFilters;
  apply(client: QueryClient, variables: TVariables): readonly OptimisticSnapshot[];
}
export interface OptimisticPolicy<TVariables, TData = unknown> {
  readonly scope: string;
  readonly updates: readonly OptimisticUpdate<TVariables>[];
  confirm?(data: TData, variables: TVariables, client: QueryClient, keys: readonly QueryKey[]): void;
}

export function optimisticQueries<TData, TVariables>(
  filters: QueryFilters,
  update: (current: TData, variables: TVariables, key: QueryKey) => TData,
): OptimisticUpdate<TVariables> {
  return {
    filters,
    apply(client, variables) {
      const snapshots: OptimisticSnapshot[] = [];
      for (const [key, previous] of client.getQueriesData<TData>(filters)) {
        if (previous === undefined) continue;
        const state = client.getQueryState(key);
        if (!state) continue;
        const next = update(previous, variables, key);
        if (next === previous) continue;
        const updatedAt = state.dataUpdatedAt;
        client.setQueryData<TData>(key, next);
        const version = client.getQueryCache().find({ queryKey: key, exact: true })?.state.dataUpdateCount;
        snapshots.push({
          key,
          current() {
            return client.getQueryCache().find({ queryKey: key, exact: true })?.state.dataUpdateCount === version;
          },
          rollback() {
            const query = client.getQueryCache().find({ queryKey: key, exact: true });
            // A live read or a successor patch is newer than this rejected intent.
            if (query && query.state.dataUpdateCount === version) client.setQueryData(key, previous, { updatedAt });
          },
        });
      }
      return snapshots;
    },
  };
}
