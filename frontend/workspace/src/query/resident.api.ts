import type {
  ResidentAutomation,
  ResidentAutomationPage,
  ResidentConnectionsPage,
  ResidentRunOutput,
  ResidentRunPage,
} from "@oc/contract/resident";
import { ocReader } from "./views/client";
import { residentAutomationDetail, residentAutomations, residentConnections,
  residentRunOutputView, residentRuns } from "./views/routes";

/** Read-only: automations live on Agents; OC records them and never writes or triggers them. */
export const residentApi = {
  automations: (signal?: AbortSignal): Promise<ResidentAutomationPage> => residentAutomations(ocReader, signal),
  automation: (ref: string, signal?: AbortSignal): Promise<ResidentAutomation> => residentAutomationDetail(ocReader, ref, signal),
  runs: (automationRef: string, signal?: AbortSignal): Promise<ResidentRunPage> => residentRuns(ocReader, automationRef, signal),
  runOutput: (runRef: string, outputRef = "primary", signal?: AbortSignal): Promise<ResidentRunOutput> =>
    residentRunOutputView(ocReader, runRef, outputRef, signal),
  connections: (signal?: AbortSignal): Promise<ResidentConnectionsPage> => residentConnections(ocReader, signal),
};
