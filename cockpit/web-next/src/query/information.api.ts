import type { InformationConnections, InformationOverview } from "@oc/contract/information";
import { apiClient } from "./api-client";

export const informationApi = {
  overview: (signal?: AbortSignal) => apiClient.get<InformationOverview>("/information", signal),
  connections: (signal?: AbortSignal) => apiClient.get<InformationConnections>("/information/connections", signal),
  process: (eventId: string) => apiClient.request<{ readonly ok: true; readonly event_id: string; readonly run: Readonly<Record<string, unknown>> }>("/information/process", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ event_id: eventId }),
  }),
};
