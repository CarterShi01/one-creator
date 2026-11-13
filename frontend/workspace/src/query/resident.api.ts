import type {
  ResidentAutomation,
  ResidentAutomationPage,
  ResidentConnectionsPage,
  ResidentRunOutput,
  ResidentRunPage,
} from "@oc/contract/resident";
import { operationReader } from "./views/client";
import { residentAutomationDetail, residentAutomations, residentConnections,
  residentRunOutputView, residentRuns } from "./views/routes";

/** Read-only: automations live on Agents; OC records them and never writes or triggers them. */
export const residentApi = {
  automations: (signal?: AbortSignal): Promise<ResidentAutomationPage> => residentAutomations(operationReader(), signal),
  automation: (ref: string, signal?: AbortSignal): Promise<ResidentAutomation> => residentAutomationDetail(operationReader(), ref, signal),
  runs: (automationRef: string, signal?: AbortSignal): Promise<ResidentRunPage> => residentRuns(operationReader(), automationRef, signal),
  runOutput: (runRef: string, outputRef = "primary", signal?: AbortSignal): Promise<ResidentRunOutput> =>
    residentRunOutputView(operationReader(), runRef, outputRef, signal),
  connections: (signal?: AbortSignal): Promise<ResidentConnectionsPage> => residentConnections(operationReader(), signal),
};
