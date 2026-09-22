import type { MessageCommandResult, MessagePage, MessageView } from "@oc/contract/message";
import { apiClient } from "./api-client";

function command(id: string, operation: "read" | "snooze" | "acknowledge",
                 expectedRevision: number, until?: string) {
  const idempotencyKey = crypto.randomUUID();
  return apiClient.request<MessageCommandResult>(
    `/messages/${encodeURIComponent(id)}/${operation}`,
    { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ expected_revision: expectedRevision,
        idempotency_key: idempotencyKey, ...(until ? { until } : {}) }) },
  );
}

export const messageApi = {
  list: (state = "open", signal?: AbortSignal) =>
    apiClient.get<MessagePage>(`/messages?state=${encodeURIComponent(state)}&limit=200`, signal),
  get: (id: string, signal?: AbortSignal) =>
    apiClient.get<MessageView>(`/messages/${encodeURIComponent(id)}`, signal),
  read: (id: string, revision: number) => command(id, "read", revision),
  snooze: (id: string, revision: number, until: string) =>
    command(id, "snooze", revision, until),
  acknowledge: (id: string, revision: number) => command(id, "acknowledge", revision),
};
