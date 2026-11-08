import { apiClient } from "./api-client";

export interface NotificationCapabilities {
  readonly ok: true;
  readonly configured: boolean;
  readonly public_key: string;
  readonly minimum_severities: readonly ("high" | "critical")[];
}

export interface NotificationSubscriptionSummary {
  readonly subscription_id: string;
  readonly enabled: boolean;
  readonly minimum_severity: "high" | "critical";
  readonly quiet_start: string;
  readonly quiet_end: string;
  readonly timezone: string;
  readonly target_path: "/" | "/m";
  readonly created_at: string;
  readonly updated_at: string;
  readonly last_success_at: string | null;
  readonly last_failure_at: string | null;
}

interface SubscriptionResult { readonly ok: true; readonly created?: boolean; readonly subscription: NotificationSubscriptionSummary }

export const notificationsApi = {
  capabilities: (signal?: AbortSignal) => apiClient.get<NotificationCapabilities>("/v1/notifications/capabilities", signal),
  subscriptions: (signal?: AbortSignal) => apiClient.get<{ ok: true; subscriptions: NotificationSubscriptionSummary[] }>("/v1/notifications/subscriptions", signal),
  subscribe: (subscription: PushSubscriptionJSON, timezone: string, targetPath: "/" | "/m" = "/") => apiClient.request<SubscriptionResult>("/v1/notifications/subscriptions", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ ...subscription, minimum_severity: "high", quiet_start: "22:00", quiet_end: "08:00", timezone, target_path: targetPath }),
  }),
  update: (id: string, changes: Partial<Pick<NotificationSubscriptionSummary, "enabled" | "minimum_severity" | "quiet_start" | "quiet_end" | "timezone" | "target_path">>) => apiClient.request<SubscriptionResult>(`/v1/notifications/subscriptions/${encodeURIComponent(id)}`, {
    method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(changes),
  }),
  remove: (id: string) => apiClient.request<{ ok: true; deleted: boolean }>(`/v1/notifications/subscriptions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  test: (id: string) => apiClient.request<{ ok: true; delivered: boolean }>("/v1/notifications/test", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ subscription_id: id }),
  }),
};
