import type { AgentCenterPage } from "@oc/contract/agent-center";
import { agentCenter } from "./views/runtime";
import { currentPrincipal, deploymentAddresses, ocReader } from "./views/client";

export const agentApi = {
  center: async (signal?: AbortSignal, cursor = ""): Promise<AgentCenterPage> =>
    agentCenter(ocReader, await currentPrincipal(signal), await deploymentAddresses(), cursor, 50, signal),
};
