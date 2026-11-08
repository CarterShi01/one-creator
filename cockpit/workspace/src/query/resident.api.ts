import type {
  ResidentAutomation,
  ResidentAutomationActionRequest,
  ResidentAutomationActionResult,
  ResidentAutomationPage,
  ResidentConnectionsPage,
  ResidentRunOutput,
  ResidentRunPage,
} from "@oc/contract/resident";
import { ocReader } from "./views/client";
import { residentAutomationAction, residentAutomationDetail, residentAutomations, residentConnections,
  residentRunOutputView, residentRuns } from "./views/routes";

export const residentApi = {
  automations: (signal?: AbortSignal): Promise<ResidentAutomationPage> => residentAutomations(ocReader, signal),
  automation: (ref: string, signal?: AbortSignal): Promise<ResidentAutomation> => residentAutomationDetail(ocReader, ref, signal),
  runs: (automationRef: string, signal?: AbortSignal): Promise<ResidentRunPage> => residentRuns(ocReader, automationRef, signal),
  runOutput: (runRef: string, outputRef = "primary", signal?: AbortSignal): Promise<ResidentRunOutput> =>
    residentRunOutputView(ocReader, runRef, outputRef, signal),
  connections: (signal?: AbortSignal): Promise<ResidentConnectionsPage> => residentConnections(ocReader, signal),
  automationAction: (request: ResidentAutomationActionRequest): Promise<ResidentAutomationActionResult> =>
    residentAutomationAction(ocReader, request),
};
