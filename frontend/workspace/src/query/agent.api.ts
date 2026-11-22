import type { DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest } from "@oc/contract/work-dispatch";
import {
  agentSetupInstruction, autopilotSetup, createAutopilotRegistration, dispatchOverview, forgetAutopilotMachine,
  setDispatchPause,
} from "./views/dispatch";
import { apiClient } from "./api-client";
import { deploymentAddresses, operationReader } from "./views/client";
import { accessCredentials, revokeCredential } from "./views/routes";

export const agentApi = {
  /** Pause state, held leases, waiting Tasks per Project and Agent reachability. */
  dispatch: (signal?: AbortSignal, project = ""): Promise<DispatchOverview> => dispatchOverview(operationReader(), project, signal),
  /** Owner-only without `project`; OC answers 403 otherwise. */
  pause: (request: DispatchPauseRequest): Promise<DispatchPauseReceipt> => setDispatchPause(operationReader(), request),
  /** How to connect an Agent, from the selected OC's own setup contract. */
  setupInstruction: (signal?: AbortSignal) => agentSetupInstruction(operationReader(), signal),
  /** How to install OC Autopilot on a machine where Code Agents run (ADR 0155). */
  autopilotSetup: async (signal?: AbortSignal) => autopilotSetup(operationReader(), (await deploymentAddresses()).publicOrigin, signal),
  /** A one-time install code for "Add machine"; spent by the install command. */
  createAutopilotRegistration: () => createAutopilotRegistration(operationReader()),
  /** Every credential of this person; `allowedAccess` turns it into the 已允许 list. */
  access: (_signal?: AbortSignal) => accessCredentials(operationReader()),
  /** End one device session or older program key at once. */
  revokeCredential: (kind: "app_session" | "hand", label: string) => revokeCredential(operationReader(), kind, label),
  /** Disconnect one OAuth-connected Agent: its access and refresh tokens stop working. */
  disconnect: (clientId: string): Promise<{ readonly ok: boolean; readonly revoked_access?: number }> =>
    operationReader().account("/v1/account/agents/disconnect", "POST", { client_id: clientId }) as Promise<{ readonly ok: boolean; readonly revoked_access?: number }>,
  /** The name this person sees for one Agent; an empty name goes back to the one it registered. */
  rename: (clientId: string, name: string): Promise<{ readonly ok: boolean; readonly label: string }> =>
    operationReader().account("/v1/account/agents/rename", "POST", { client_id: clientId, name }) as Promise<{ readonly ok: boolean; readonly label: string }>,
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
