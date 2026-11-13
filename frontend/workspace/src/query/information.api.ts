import type { InformationOverview } from "@oc/contract/information";
import { apiClient } from "./api-client";
import { currentPrincipal, operationReader } from "./views/client";
import { processInformationEvent } from "./views/routes";

export const informationApi = {
  overview: (signal?: AbortSignal) => apiClient.get<InformationOverview>("/v1/information/events?limit=100", signal),
  process: async (eventId: string) => processInformationEvent(operationReader(), await currentPrincipal(), eventId) as Promise<{
    readonly ok: true; readonly event_id: string; readonly run: Readonly<Record<string, unknown>>;
  }>,
};
