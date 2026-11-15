/**
 * 自动化: the router seat, its definition, and every message with who it waits for.
 * The page calls these "hub" queries so they are not confused with the
 * schedule records under `automation` (Agent-reported automations).
 */
import type {
  Attention, AutomationOverview, Decision, DefinitionDraft, DefinitionVersion, HubMessage,
  HubMessagePage, RouterDefinition, RouterSeat,
} from "@oc/contract/automation";
import { ocReader, operationReader } from "./views/client";
import { rejected } from "./views/reader";

function shaped<T>(value: unknown, schema: string): T {
  if (value == null || typeof value !== "object" || (value as { schema?: unknown }).schema !== schema) {
    throw rejected(502, "unsupported_answer", schema);
  }
  return value as T;
}

function required<T>(value: unknown): T {
  if (value == null || typeof value !== "object") throw rejected(404, "not_found");
  return value as T;
}

export const hubApi = {
  attention: async (signal?: AbortSignal): Promise<Attention> =>
    shaped(await ocReader.get("/v1/attention", signal), "oc.attention/1"),
  overview: async (signal?: AbortSignal): Promise<AutomationOverview> =>
    shaped(await ocReader.get("/v1/automation/overview", signal), "oc.automation-overview/1"),
  messages: async (filter: string, type: string, signal?: AbortSignal): Promise<HubMessagePage> => {
    const query = new URLSearchParams({ filter, limit: "400", ...(type ? { type } : {}) });
    return shaped(await ocReader.get(`/v1/automation/messages?${query}`, signal), "oc.automation-messages/1");
  },
  message: async (ref: string, signal?: AbortSignal): Promise<HubMessage> =>
    required(await ocReader.get(`/v1/automation/message?message_ref=${encodeURIComponent(ref)}`, signal)),
  definitions: async (signal?: AbortSignal): Promise<readonly DefinitionVersion[]> =>
    required<{ definitions: readonly DefinitionVersion[] }>(await ocReader.get("/v1/automation/definitions", signal)).definitions,
  definition: async (version: number, signal?: AbortSignal): Promise<RouterDefinition> =>
    required<{ definition: RouterDefinition }>(await ocReader.get(`/v1/automation/definition?version=${version}`, signal)).definition,
  taskOrigin: async (taskRef: string, signal?: AbortSignal): Promise<readonly Decision[]> =>
    required<{ decisions: readonly Decision[] }>(await ocReader.get(`/v1/automation/task-origin?task_ref=${encodeURIComponent(taskRef)}`, signal)).decisions,

  setSeat: (candidate: { client_id: string; label: string; agent: string }) =>
    operationReader().post("/v1/automation/seat", candidate) as Promise<{ seat: RouterSeat }>,
  setSeatState: (state: "on" | "paused") =>
    operationReader().post("/v1/automation/seat/state", { state }) as Promise<{ seat: RouterSeat }>,
  removeSeat: () => operationReader().post("/v1/automation/seat/remove", {}) as Promise<{ seat: null }>,
  saveDefinition: (baseVersion: number, draft: DefinitionDraft) =>
    operationReader().post("/v1/automation/definition", { base_version: baseVersion, ...draft }) as Promise<{ changed: boolean; definition: RouterDefinition }>,
  restoreDefinition: (version: number) =>
    operationReader().post("/v1/automation/definition/restore", { version }) as Promise<{ changed: boolean; definition: RouterDefinition }>,
  confirmWork: (decisionId: string, approve: boolean) =>
    operationReader().post("/v1/automation/work/confirm", { decision_id: decisionId, approve }) as Promise<{ decision: Decision }>,
  /** The person looked at this project, task or area: clear its unseen-change dot. */
  markSeen: (subjectRef: string) =>
    operationReader().post("/v1/automation/seen", { subject_ref: subjectRef }) as Promise<{ changed: boolean; marked: number }>,
};
