import type { DispatchOverview, DispatchPauseReceipt, DispatchPauseRequest, LeaseControlAction, LeaseReceipt } from "@oc/contract/work-dispatch";
import {
  agentSetupInstruction, agentSetupState, controlHostedSession, createHostingRegistration, dispatchOverview, forgetHostingMachine, hostingSetup,
  setDispatchPause,
} from "./views/dispatch";
import { deploymentAddresses, operationReader, reportedPublicOrigin } from "./views/client";
import { accessCredentials, revokeCredential } from "./views/routes";

export const agentApi = {
  /** Pause state, held leases, waiting Tasks per Project and Agent reachability. */
  dispatch: (signal?: AbortSignal, project = ""): Promise<DispatchOverview> => dispatchOverview(operationReader(), project, signal),
  /** Owner-only without `project`; OC answers 403 otherwise. */
  pause: (request: DispatchPauseRequest): Promise<DispatchPauseReceipt> => setDispatchPause(operationReader(), request),
  controlSession: (sessionRef: string, action: LeaseControlAction, options: {
    readonly note?: string; readonly expectedControlRevision?: number;
  } = {}): Promise<LeaseReceipt> => controlHostedSession(operationReader(), sessionRef, action, options),
  /** How to connect an Agent, from the selected OC's own setup contract. */
  setupInstruction: (signal?: AbortSignal) => agentSetupInstruction(operationReader(), signal),
  /** The same contract, as what the Agent page may copy or why it cannot (spec 8.1). */
  setupState: async (signal?: AbortSignal) => agentSetupState(operationReader(), await reportedPublicOrigin(), signal),
  /** How a computer without a desktop joins hosting (托管), from this OC's setup contract. */
  hostingSetup: async (signal?: AbortSignal) => hostingSetup(operationReader(), (await deploymentAddresses()).publicOrigin, signal),
  /** A one-time install code for "添加没有桌面的电脑"; spent by the install command. */
  createHostingRegistration: () => createHostingRegistration(operationReader()),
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
  /**
   * Remove a hosting computer: forget it in Work, then revoke the credential it
   * used through the account route for one credential
   * (`DELETE /v1/account/credentials/hand/<label>`).
   */
  removeHostingMachine: async (machine: string) => {
    const result = await forgetHostingMachine(operationReader(), machine);
    const revocations = await Promise.allSettled(result.credential_labels.map((label) =>
      revokeCredential(operationReader(), "hand", label)));
    if (revocations.some((entry) => entry.status === "rejected")) {
      throw new Error("电脑已移除，但它的访问授权没能全部撤销。请到 Agent › 已允许 里检查并撤销。");
    }
    return result;
  },
};
