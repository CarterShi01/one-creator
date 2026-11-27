/**
 * Reads behind the resource page: the ribbon catalog, the Review cards and
 * the Activity rows for one resource and its selected object.
 */
import { useMemo, useSyncExternalStore } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  actionsQueries, activityFromAgentChanges, activityPath, agentKnowledgeApi, changeNotices,
  filterActivity, filterReview, hubQueries, markReceipts, operationsApi, probeQueries, queryKeys, reviewFromAttention,
  reviewFromDrafts, reviewFromSessions, ribbonActions, spaceFilesApi, useAfterFirstPaint, fallbackPoll,
} from "@/query";
import type { ActionTarget, ActivityEntry, ResourceModule, ReviewItem } from "@/query";
import type { OcAction } from "@oc/contract/actions";
import { directActionsVersion, knowsCommand, observeDirectActions } from "./direct-actions";
import { changeHistoryApi, changeHistoryKeys } from "@/query/change-history.api";
import { activityFromChangeHistory } from "@/query/views/resource-activity";
import { statusOf } from "@/query/views/reader";

/** The selection's actions, before availability (the page's facts) is applied. */
export function useRibbon(module: ResourceModule, target?: ActionTarget, ready = true): {
  readonly actions: readonly OcAction[];
  readonly pending: boolean;
} {
  const catalog = useQuery({ ...actionsQueries.catalog(), enabled: ready });
  const handlers = useSyncExternalStore(observeDirectActions, directActionsVersion);
  return useMemo(() => {
    const actions = ribbonActions(catalog.data?.actions ?? [], module, target, knowsCommand);
    return { actions, pending: catalog.isPending };
    // `handlers` is the registry version: a page registering a handler shows its button.
  }, [catalog.data, catalog.isPending, module, target?.kind, target?.id, target?.title, handlers]); // eslint-disable-line react-hooks/exhaustive-deps
}

/**
 * Review cards for the page. The attention kinds come from `/v1/attention`;
 * 归档方案 and 团队草案 read their own lists only on the page that shows them.
 */
export function useReview(module: ResourceModule, target?: ActionTarget, ready = true): {
  readonly items: readonly ReviewItem[];
  readonly pending: boolean;
  readonly failed: boolean;
} {
  const shellReady = useAfterFirstPaint();
  const attention = useQuery({ ...hubQueries.attention(), enabled: ready && shellReady });
  const sessions = useQuery({
    queryKey: queryKeys.agent.sessions(""), enabled: ready && module === "agent", staleTime: 10_000, retry: false,
    refetchInterval: fallbackPoll(15_000),
    queryFn: ({ signal }) => agentKnowledgeApi.sessions("", signal, 200),
  });
  const drafts = useQuery({
    queryKey: [...queryKeys.operations.all, "drafts"] as const,
    queryFn: ({ signal }) => operationsApi.drafts(signal),
    enabled: ready && module === "team", staleTime: 10_000, retry: false,
  });
  return useMemo(() => {
    const items: ReviewItem[] = [...reviewFromAttention(attention.data?.items ?? [])];
    if (module === "agent") items.push(...reviewFromSessions(sessions.data?.sessions ?? []));
    if (module === "team") items.push(...reviewFromDrafts(drafts.data?.drafts ?? []));
    const secondaryPending = module === "agent" ? sessions.isPending
      : module === "team" ? drafts.isPending : false;
    const secondaryFailed = module === "agent" ? sessions.isError && !sessions.data
      : module === "team" ? drafts.isError && !drafts.data : false;
    return {
      items: filterReview(items, module, target),
      pending: attention.isPending || secondaryPending,
      failed: (attention.isError && !attention.data) || secondaryFailed,
    };
  }, [attention.data, attention.isPending, attention.isError,
    sessions.data, sessions.isPending, sessions.isError,
    drafts.data, drafts.isPending, drafts.isError,
    module, target]);
}

/**
 * Default to durable, intent-level reports. Keep unlinked old history as
 * single-change evidence, and never group it by actor, session or a time window.
 */
export function useActivity(module: ResourceModule, target?: ActionTarget, ready = true): {
  readonly entries: readonly ActivityEntry[];
  readonly self: string;
  readonly pending: boolean;
  readonly failed: boolean;
} {
  const path = activityPath(module, target);
  const operations = useQuery({
    queryKey: changeHistoryKeys.list(path ?? ""),
    queryFn: ({ signal }) => changeHistoryApi.list(path!, signal),
    enabled: ready && path !== null, staleTime: 5_000, retry: false,
    refetchInterval: fallbackPoll(15_000),
  });
  const history = useQuery({
    queryKey: queryKeys.spaceFiles.history(path ?? ""),
    queryFn: ({ signal }) => spaceFilesApi.history(path!, "", signal),
    enabled: ready && path !== null, staleTime: 5_000, retry: false,
  });
  const notices = useQuery({ ...hubQueries.messages("open", "change"), enabled: ready });
  const principal = useQuery(probeQueries.principal());
  return useMemo(() => {
    const operationBlocked = operations.isError && [401, 403].includes(statusOf(operations.error) ?? 0);
    const historyBlocked = history.isError && [401, 403].includes(statusOf(history.error) ?? 0);
    const reports = operationBlocked ? [] : operations.data?.operations ?? [];
    const rows = [
      ...activityFromChangeHistory(reports, historyBlocked ? [] : history.data?.entries ?? []),
      ...activityFromAgentChanges(notices.data?.messages ?? []),
    ];
    const marked = markReceipts(rows, changeNotices(notices.data?.messages ?? []));
    return {
      entries: filterActivity(marked, module, target),
      self: principal.data?.principal?.id ?? "",
      pending: path !== null && (history.isPending || operations.isPending),
      failed: (operations.isError && (!operations.data || operationBlocked) && statusOf(operations.error) !== 404)
        || (history.isError && (!history.data || historyBlocked) && reports.length === 0
          && !(operations.isSuccess && statusOf(history.error) === 403)),
    };
  }, [operations.data, operations.isPending, operations.isError, operations.error, history.data, history.isPending,
    history.isError, history.error, operations.isSuccess, notices.data, principal.data, module, path, target]);
}
