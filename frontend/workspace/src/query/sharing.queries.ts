import { infiniteQueryOptions, queryOptions } from "@tanstack/react-query";
import type { MailboxFolder } from "@oc/contract/sharing";
import { sharingApi } from "./sharing.api";

export const sharingKeys = {
  all: ["account-sharing"] as const,
  status: ["account-sharing", "status"] as const,
  drafts: ["account-sharing", "drafts"] as const,
  draft: (id: string) => ["account-sharing", "draft", id] as const,
  draftFile: (id: string, path: string, revision: number) => ["account-sharing", "draft-file", id, path, revision] as const,
  mailbox: (folder: MailboxFolder) => ["account-sharing", "mailbox", folder] as const,
  item: (id: string) => ["account-sharing", "item", id] as const,
  importPreview: (id: string) => ["account-sharing", "import-preview", id] as const,
  catalog: (query: string, harness: string) => ["operations", "sharing-expert-catalog", query, harness] as const,
  sourceVersion: (ref: string) => ["space", "sharing-source-version", ref] as const,
};

export const sharingQueries = {
  status: () => queryOptions({
    queryKey: sharingKeys.status, queryFn: ({ signal }) => sharingApi.status(signal), staleTime: 10_000, retry: false,
  }),
  drafts: () => queryOptions({
    queryKey: sharingKeys.drafts, queryFn: ({ signal }) => sharingApi.drafts(signal), staleTime: 10_000, retry: false,
  }),
  draft: (id: string) => queryOptions({
    queryKey: sharingKeys.draft(id), queryFn: ({ signal }) => sharingApi.draft(id, signal), staleTime: 0, retry: false,
  }),
  draftFile: (id: string, path: string, revision: number) => queryOptions({
    queryKey: sharingKeys.draftFile(id, path, revision),
    queryFn: ({ signal }) => sharingApi.draftFile(id, path, signal), staleTime: 0, retry: false,
  }),
  mailbox: (folder: MailboxFolder) => infiniteQueryOptions({
    queryKey: sharingKeys.mailbox(folder), initialPageParam: "",
    queryFn: ({ signal, pageParam }) => sharingApi.mailbox(folder, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 0, retry: false,
  }),
  item: (id: string) => queryOptions({
    queryKey: sharingKeys.item(id), queryFn: ({ signal }) => sharingApi.item(id, signal), staleTime: 0, retry: false,
  }),
  importPreview: (id: string) => queryOptions({
    queryKey: sharingKeys.importPreview(id), queryFn: ({ signal }) => sharingApi.importPreview(id, signal), staleTime: 0, retry: false,
  }),
  catalog: (query = "", harness = "") => queryOptions({
    queryKey: sharingKeys.catalog(query, harness),
    queryFn: ({ signal }) => sharingApi.catalog(query, harness, signal), staleTime: 5 * 60_000, retry: false,
  }),
  sourceVersion: (ref: string) => queryOptions({
    queryKey: sharingKeys.sourceVersion(ref),
    queryFn: ({ signal }) => sharingApi.sourceVersion(ref, signal), staleTime: 10_000, retry: false,
  }),
};
