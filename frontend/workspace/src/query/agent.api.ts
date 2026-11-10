import type { AgentPingReceipt, DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest } from "@oc/contract/work-dispatch";
import {
  agentSetupInstruction, autopilotSetup, createAutopilotRegistration, dispatchOverview, forgetAutopilotMachine,
  pingAgent, setDispatchPause,
} from "./views/dispatch";
import { apiClient } from "./api-client";
import { deploymentAddresses, ocReader } from "./views/client";

export const agentApi = {
  /** Pause state, held leases, waiting Tasks per Project and Agent reachability. */
  dispatch: (signal?: AbortSignal, project = ""): Promise<DispatchOverview> => dispatchOverview(ocReader, project, signal),
  /** Owner-only without `project`; OC answers 403 otherwise. */
  pause: (request: DispatchPauseRequest): Promise<DispatchPauseReceipt> => setDispatchPause(ocReader, request),
  ping: (agentKey: string): Promise<AgentPingReceipt> => pingAgent(ocReader, agentKey),
  /** The copyable setup sentence, pointing at the selected OC's own `/setup`. */
  setupInstruction: async () => agentSetupInstruction((await deploymentAddresses()).publicOrigin),
  /** How to install OC Autopilot on a machine where Code Agents run (ADR 0155). */
  autopilotSetup: async (signal?: AbortSignal) => autopilotSetup(ocReader, (await deploymentAddresses()).publicOrigin, signal),
  /** A one-time install code for "Add machine"; spent by the install command. */
  createAutopilotRegistration: () => createAutopilotRegistration(ocReader),
  /** Remove a machine: forget it in Work, then revoke the credential it used. */
  removeAutopilotMachine: async (machine: string) => {
    const result = await forgetAutopilotMachine(ocReader, machine);
    for (const label of result.credential_labels) {
      await apiClient.request(`/v1/account/hands/hand/${encodeURIComponent(label)}`, { method: "DELETE" }).catch(() => undefined);
    }
    return result;
  },
};
