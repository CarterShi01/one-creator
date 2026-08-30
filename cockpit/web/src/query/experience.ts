import { useQuery } from "@tanstack/react-query";
import {
  fetchAutomationPage,
  fetchCreateOptions,
  fetchDeskPage,
  fetchKnowledgePage,
  fetchOverview,
  fetchSpacePage,
  fetchResourcePage,
  fetchRoleMap,
  fetchSystemPage,
  fetchWorkPage,
  fetchWorkItemPage,
  fetchRunPage,
} from "../api";
import { queryKeys } from "./keys";

export const useOverviewQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.overview,
  queryFn: fetchOverview,
  staleTime: 60_000,
  enabled,
});

export const useWorkQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.work,
  queryFn: fetchWorkPage,
  staleTime: 30_000,
  enabled,
});

export const useWorkItemQuery = (id: string, enabled = true) => useQuery({
  queryKey: queryKeys.workItem(id),
  queryFn: () => fetchWorkItemPage(id),
  staleTime: 15_000,
  enabled: enabled && Boolean(id),
});

export const useRunQuery = (board: string, cardId: number, enabled = true) => useQuery({
  queryKey: queryKeys.run(board, cardId),
  queryFn: () => fetchRunPage(board, cardId),
  staleTime: 10_000,
  enabled: enabled && Boolean(board) && Number.isSafeInteger(cardId),
});

export const useSpaceQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.space,
  queryFn: fetchSpacePage,
  staleTime: 60_000,
  enabled,
});

export const useResourceQuery = (kind: string, id: string, enabled = true) => useQuery({
  queryKey: queryKeys.resource(kind, id),
  queryFn: () => fetchResourcePage(kind, id),
  staleTime: 30_000,
  enabled: enabled && Boolean(kind) && Boolean(id),
});

export const useAutomationQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.automation,
  queryFn: fetchAutomationPage,
  staleTime: 30_000,
  enabled,
});

export const useKnowledgeQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.knowledge,
  queryFn: fetchKnowledgePage,
  staleTime: 60_000,
  enabled,
});

export const useDeskQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.desk,
  queryFn: fetchDeskPage,
  staleTime: 30_000,
  enabled,
});

export const useSystemQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.system,
  queryFn: fetchSystemPage,
  staleTime: 30_000,
  refetchInterval: 60_000,
  enabled,
});

export const useRoleMapQuery = (enabled = true) => useQuery({
  queryKey: queryKeys.roleMap,
  queryFn: fetchRoleMap,
  staleTime: Number.POSITIVE_INFINITY,
  enabled,
});

export const useCreateOptionsQuery = (enabled: boolean) => useQuery({
  queryKey: queryKeys.createOptions,
  queryFn: fetchCreateOptions,
  staleTime: 60_000,
  enabled,
});
