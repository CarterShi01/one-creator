import { queryOptions } from "@tanstack/react-query";
import type { AccountCredential, MyAccount } from "@oc/contract/account";
import { apiClient } from "./api-client";

export const accountCenterKeys = { all: ["account-center"] as const, self: ["account-center", "self"] as const, credentials: ["account-center", "credentials"] as const };
export const accountCenterApi = {
  self: (signal?: AbortSignal) => apiClient.get<MyAccount>("/v1/account/self", signal),
  credentials: (signal?: AbortSignal) => apiClient.get<{ readonly ok: boolean; readonly hands: readonly AccountCredential[] }>("/v1/account/hands", signal),
  revoke: (credential: Pick<AccountCredential, "kind" | "label" | "oauth_client_id">) => credential.kind === "oauth_mcp"
    ? apiClient.request<{ readonly ok: boolean }>("/v1/account/agents/disconnect", {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ client_id: credential.oauth_client_id }),
    })
    : apiClient.request<{ readonly ok: boolean }>(`/v1/account/credentials/${encodeURIComponent(credential.kind)}/${encodeURIComponent(credential.label)}`, { method: "DELETE" }),
};
export const accountCenterQueries = {
  self: () => queryOptions({ queryKey: accountCenterKeys.self, queryFn: ({ signal }) => accountCenterApi.self(signal), staleTime: 10_000, retry: false }),
  credentials: () => queryOptions({ queryKey: accountCenterKeys.credentials, queryFn: ({ signal }) => accountCenterApi.credentials(signal), staleTime: 10_000, retry: false }),
};

export function revocableAccountCredentials(rows: readonly AccountCredential[], now = Date.now()): readonly AccountCredential[] {
  const clients = new Set<string>();
  return rows.filter((row) => {
    if (row.revoked || (row.expires_at && (!Number.isFinite(Date.parse(row.expires_at)) || Date.parse(row.expires_at) <= now))) return false;
    if (row.kind === "oauth_mcp") {
      if (!row.oauth_client_id || clients.has(row.oauth_client_id)) return false;
      clients.add(row.oauth_client_id);
      return true;
    }
    return row.kind === "app_session" || row.kind === "hand" || row.kind === "architecture" || row.kind === "client";
  });
}
