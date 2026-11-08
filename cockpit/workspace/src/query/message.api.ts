import type { MessageCommandResult, MessagePage, MessageView } from "@oc/contract/message";
import { ocReader } from "./views/client";
import { message, messageCommand, messages } from "./views/routes";

function command(id: string, operation: "read" | "snooze" | "acknowledge",
                 expectedRevision: number, until?: string): Promise<MessageCommandResult> {
  const idempotencyKey = crypto.randomUUID();
  return messageCommand(ocReader, id, operation, {
    expected_revision: expectedRevision,
    idempotency_key: idempotencyKey, ...(until ? { until } : {}),
  }) as Promise<MessageView> as unknown as Promise<MessageCommandResult>;
}

export const messageApi = {
  list: (state = "open", signal?: AbortSignal): Promise<MessagePage> =>
    messages(ocReader, { state, limit: "200" }, signal),
  get: (id: string, signal?: AbortSignal): Promise<MessageView> => message(ocReader, id, signal),
  read: (id: string, revision: number) => command(id, "read", revision),
  snooze: (id: string, revision: number, until: string) =>
    command(id, "snooze", revision, until),
  acknowledge: (id: string, revision: number) => command(id, "acknowledge", revision),
};
