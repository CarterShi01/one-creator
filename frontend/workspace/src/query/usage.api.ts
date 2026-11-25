/**
 * This OC's usage ledger (`GET /v1/usage`, `POST /v1/usage/views`; Contexture ADR 026).
 *
 * The server records Agent Tool calls and the person's writes by itself. The one
 * thing it cannot see is a person *opening* an object, because the four resource
 * pages are composed from list reads: the page reports that with `reportView`,
 * once per object it opens. Ranking reads `usageQueries.byPrefix`.
 */
import { queryOptions } from "@tanstack/react-query";
import { apiClient } from "./api-client";
import { queryKeys } from "./keys";
import { operationReader } from "./views/client";

/** One subject's usage as the server reports it. */
export interface UsageRow {
  readonly subject: string;
  readonly last_read_at: string | null;
  readonly last_write_at: string | null;
  readonly last_actor: string | null;
  /** `{"7d": {"read": 3, "write": 1}}` per window. */
  readonly counts: Readonly<Record<string, { readonly read: number; readonly write: number }>>;
  /** Only for ordering; never shown. */
  readonly score: number;
}

export interface UsagePage {
  readonly schema: "oc.usage/1";
  readonly enabled: boolean;
  readonly prefix: string;
  readonly subjects: readonly UsageRow[];
}

export const usageApi = {
  byPrefix: (prefix: string, signal?: AbortSignal) =>
    apiClient.get<UsagePage>(`/v1/usage?${new URLSearchParams({ prefix }).toString()}`, signal),
  /** A person opened these objects; fire and forget, never blocks the page. */
  reportView: (subjects: readonly string[]) =>
    operationReader().post("/v1/usage/views", { subjects: [...subjects] }).then(() => undefined, () => undefined),
};

export const usageQueries = {
  byPrefix: (prefix: string) => queryOptions({
    queryKey: queryKeys.usage(prefix),
    queryFn: ({ signal }) => usageApi.byPrefix(prefix, signal).catch(() => null),
    staleTime: 30_000,
    retry: false,
  }),
};

/** The server's rows by subject; empty when the ledger is off or the server predates it. */
export function usageBySubject(page: UsagePage | null | undefined): ReadonlyMap<string, UsageRow> {
  return new Map((page?.enabled ? page.subjects : []).map((row) => [row.subject, row] as const));
}
