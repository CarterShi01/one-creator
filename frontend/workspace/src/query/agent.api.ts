import type { AgentPingReceipt, DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest } from "@oc/contract/work-dispatch";
import {
  agentSetupInstruction, autopilotSetup, createAutopilotRegistration, dispatchOverview, forgetAutopilotMachine,
  pingAgent, setDispatchPause,
} from "./views/dispatch";
import { apiClient } from "./api-client";
import { deploymentAddresses, operationReader } from "./views/client";

export const agentApi = {
  /** Pause state, held leases, waiting Tasks per Project and Agent reachability. */
  dispatch: (signal?: AbortSignal, project = ""): Promise<DispatchOverview> => dispatchOverview(operationReader(), project, signal),
  /** Owner-only without `project`; OC answers 403 otherwise. */
  pause: (request: DispatchPauseRequest): Promise<DispatchPauseReceipt> => setDispatchPause(operationReader(), request),
  ping: (agentKey: string): Promise<AgentPingReceipt> => pingAgent(operationReader(), agentKey),
  /** The copyable setup sentence, pointing at the selected OC's own `/setup`. */
  setupInstruction: async () => agentSetupInstruction((await deploymentAddresses()).publicOrigin),
  /** How to install OC Autopilot on a machine where Code Agents run (ADR 0155). */
  autopilotSetup: async (signal?: AbortSignal) => autopilotSetup(operationReader(), (await deploymentAddresses()).publicOrigin, signal),
  /** A one-time install code for "Add machine"; spent by the install command. */
  createAutopilotRegistration: () => createAutopilotRegistration(operationReader()),
  /** Remove a machine: forget it in Work, then revoke the credential it used. */
  removeAutopilotMachine: async (machine: string) => {
    const client = apiClient.forOperation();
    const result = await forgetAutopilotMachine(operationReader(), machine);
    const revocations = await Promise.allSettled(result.credential_labels.map((label) =>
      client.request(`/v1/account/hands/hand/${encodeURIComponent(label)}`, { method: "DELETE" })));
    if (revocations.some((entry) => entry.status === "rejected")) {
      throw new Error("机器已移除，但部分访问授权未能撤销。请在程序访问页检查并重试撤销。");
    }
    return result;
  },
};
