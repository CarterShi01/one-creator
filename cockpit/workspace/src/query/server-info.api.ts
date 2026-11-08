import { queryOptions } from "@tanstack/react-query";
import { apiClient } from "./api-client";
import { queryKeys } from "./keys";

/** Public `GET /v1/server-info`: deployment addresses and the API contract version. */
export interface ServerInfo {
  readonly schema: "oc.server-info/1";
  readonly product_version: string;
  readonly api_contract: number;
  readonly official_origin: string | null;
  readonly public_origin: string | null;
  readonly workbench: { readonly url: string | null; readonly sso_enabled: boolean };
}

export const serverInfoApi = {
  get: (signal?: AbortSignal) => apiClient.get<ServerInfo>("/v1/server-info", signal),
};

export const serverInfoQueries = {
  get: () => queryOptions({
    queryKey: queryKeys.serverInfo(),
    queryFn: ({ signal }) => serverInfoApi.get(signal),
    staleTime: 5 * 60_000,
    retry: 1,
  }),
};

/** A deployment-supplied origin is only used when it is a plain http(s) origin. */
export function safeOrigin(raw: unknown): string | null {
  if (typeof raw !== "string" || !raw) return null;
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:" && url.protocol !== "http:") return null;
    if (url.username || url.password) return null;
    return url.origin;
  } catch { return null; }
}
