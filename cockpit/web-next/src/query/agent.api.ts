import type { AgentCenterPage } from "@oc/contract/agent-center";
import { apiClient } from "./api-client";

export const agentApi = {
  center: (signal?: AbortSignal, cursor = "") => apiClient.get<AgentCenterPage>(
    `/agent-center?limit=50${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    signal,
  ),
};
