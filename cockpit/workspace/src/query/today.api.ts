import type { CockpitOverview } from "@oc/contract/experience";
import { apiClient } from "./api-client";

export const todayApi = {
  overview: (signal?: AbortSignal) => apiClient.get<CockpitOverview>("/overview", signal),
};
