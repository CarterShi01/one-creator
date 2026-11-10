import type { AgentPingReceipt, DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest } from "@oc/contract/work-dispatch";
import { agentSetupInstruction, dispatchOverview, pingAgent, setDispatchPause } from "./views/dispatch";
import { deploymentAddresses, ocReader } from "./views/client";

export const agentApi = {
  /** Pause state, held leases, waiting Tasks per Project and Agent reachability. */
  dispatch: (signal?: AbortSignal, project = ""): Promise<DispatchOverview> => dispatchOverview(ocReader, project, signal),
  /** Owner-only without `project`; OC answers 403 otherwise. */
  pause: (request: DispatchPauseRequest): Promise<DispatchPauseReceipt> => setDispatchPause(ocReader, request),
  ping: (agentKey: string): Promise<AgentPingReceipt> => pingAgent(ocReader, agentKey),
  /** The copyable setup sentence, pointing at the selected OC's own `/setup`. */
  setupInstruction: async () => agentSetupInstruction((await deploymentAddresses()).publicOrigin),
};
