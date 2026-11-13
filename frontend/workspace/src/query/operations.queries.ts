import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { CockpitApiError } from "@frontend/frontend-core";
import { TeamTreeActorMismatch } from "@oc/contract/team-tree";
import { operationsApi } from "./operations.api";
import { queryKeys } from "./keys";
import type { PrincipalProbe } from "./api-client";

export const operationsQueries = {
  teamTree: () => queryOptions({
    queryKey: queryKeys.operations.teamTree(),
    queryFn: async ({ signal, client }) => {
      try {
        const tree = await operationsApi.teamTree(signal);
        const principal = client.getQueryData<PrincipalProbe>(queryKeys.probe.principal());
        if (tree.schema === "oc.team-tree/2" && tree.view.actor_id !== principal?.principal?.id) {
          throw new TeamTreeActorMismatch();
        }
        return tree;
      } catch (error) {
        client.getQueryCache().find({ queryKey: queryKeys.operations.teamTree() })?.setState({ data: undefined, dataUpdatedAt: 0 });
        if (error instanceof TeamTreeActorMismatch || (error instanceof CockpitApiError && (error.status === 401 || error.status === 403))) {
          const otherBusiness = (query: { readonly queryKey: readonly unknown[] }) =>
            query.queryKey[0] !== "deployment-probe" && !(query.queryKey[0] === "operations" && query.queryKey[1] === "team-tree");
          // Settle this rejection before invalidating ancestors: unmounting it mid-fetch cancels the error.
          setTimeout(() => {
            void client.resetQueries({ predicate: (query) => otherBusiness(query) && query.isActive() });
            client.removeQueries({ predicate: (query) => otherBusiness(query) && !query.isActive() });
            void client.invalidateQueries({ queryKey: queryKeys.probe.principal() });
          }, 0);
        }
        throw error;
      }
    },
    staleTime: 0,
    gcTime: 0,
    retry: false,
    retryOnMount: false,
  }),
  roleMap: () => queryOptions({
    queryKey: queryKeys.operations.roleMap(),
    queryFn: ({ signal }) => operationsApi.roleMap(signal),
    staleTime: 300_000,
  }),
  graphStatus: () => queryOptions({
    queryKey: queryKeys.operations.graphStatus(),
    queryFn: async ({ signal }) => {
      try {
        return await operationsApi.graphStatus(signal);
      } catch (error) {
        // A static OC App (or an older Panel) has no graph routes: not an error.
        if (error instanceof CockpitApiError && error.status === 404) return null;
        throw error;
      }
    },
    staleTime: 0,
    refetchInterval: () => fallbackPoll(5_000),
  }),
  graphHistory: (enabled: boolean) => queryOptions({
    queryKey: queryKeys.operations.graphHistory(),
    queryFn: ({ signal }) => operationsApi.graphHistory(50, signal),
    staleTime: 0,
    enabled,
  }),
  graphDiff: (from: string, to: string) => queryOptions({
    queryKey: queryKeys.operations.graphDiff(from, to),
    queryFn: ({ signal }) => operationsApi.graphDiff(from, to, signal),
    staleTime: 300_000,
    enabled: Boolean(from && to),
  }),
};
