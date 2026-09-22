import type { MessagePage, MessageView } from "../../contract/message.js";

type Row = Record<string, unknown>;

function object(value: unknown, label: string): Row {
  if (value == null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${label} must be an object`);
  }
  return value as Row;
}

function messageView(value: unknown): MessageView {
  const view = object(value, "MessageView");
  const message = object(view.message, "Message");
  if (view.schema !== "oc.message-view/1" || message.schema !== "oc.message/1") {
    throw new Error("Message schema is unsupported");
  }
  if (typeof message.message_id !== "string" || typeof message.ref !== "string"
      || message.ref !== `message://${message.message_id}`) {
    throw new Error("Message identity is invalid");
  }
  if (!Array.isArray(message.subject_refs) || !Array.isArray(message.evidence_refs)) {
    throw new Error("Message refs are invalid");
  }
  return value as MessageView;
}

export function messagePage(value: unknown): MessagePage {
  const page = object(value, "MessagePage");
  if (page.schema !== "oc.message-page/1" || !Array.isArray(page.messages)) {
    throw new Error("Message page schema is unsupported");
  }
  const source = object(page.source, "Message source");
  if (source.ok !== true || source.owner !== "message") {
    throw new Error("Message source is unavailable");
  }
  return {
    ...(page as unknown as MessagePage),
    messages: page.messages.map(messageView),
  };
}

export { messageView };
