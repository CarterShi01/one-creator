import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { systemApi } from "./system.api";

export const systemQueries = {
  deskSearch: (path: string, query: string) => queryOptions({ queryKey: queryKeys.system.deskSearch(path, query), queryFn: ({ signal }) => systemApi.searchDesk(query, path, signal), enabled: Boolean(query.trim()), retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false, refetchOnMount: false, staleTime: Infinity }),
  connectionSetup: () => queryOptions({ queryKey: queryKeys.system.connectionSetup(), queryFn: ({ signal }) => systemApi.connectionSetup(signal), staleTime: 10_000 }),
  onboarding: () => queryOptions({ queryKey: queryKeys.system.onboarding(), queryFn: ({ signal }) => systemApi.onboarding(signal), staleTime: 5_000, refetchInterval: 10_000 }),
  status: () => queryOptions({ queryKey: queryKeys.system.status(), queryFn: ({ signal }) => systemApi.status(signal), staleTime: 15_000 }),
  externalTools: () => queryOptions({ queryKey: queryKeys.system.externalTools(), queryFn: ({ signal }) => systemApi.externalTools(signal), staleTime: 5_000, refetchInterval: 10_000 }),
  hands: () => queryOptions({ queryKey: queryKeys.system.hands(), queryFn: ({ signal }) => systemApi.hands(signal), staleTime: 10_000 }),
  myAccess: () => queryOptions({ queryKey: queryKeys.system.myAccess(), queryFn: ({ signal }) => systemApi.myAccess(signal), staleTime: 5_000 }),
  members: () => queryOptions({ queryKey: queryKeys.system.members(), queryFn: ({ signal }) => systemApi.members(signal), staleTime: 5_000 }),
  desk: () => queryOptions({ queryKey: queryKeys.system.desk(), queryFn: ({ signal }) => systemApi.desk(signal), staleTime: 15_000 }),
  deskList: (path: string) => queryOptions({ queryKey: queryKeys.system.deskList(path), queryFn: ({ signal }) => systemApi.listDesk(path, signal), staleTime: 5_000 }),
  deskStat: (path: string) => queryOptions({ queryKey: queryKeys.system.deskStat(path), queryFn: ({ signal }) => systemApi.statDesk(path, signal), staleTime: 5_000 }),
  deskRead: (path: string) => queryOptions({ queryKey: queryKeys.system.deskRead(path), queryFn: ({ signal }) => systemApi.readDesk(path, signal), staleTime: 30_000 }),
};
