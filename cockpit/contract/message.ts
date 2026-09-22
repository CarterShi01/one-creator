export type MessageKind = "action_required" | "update";
export type MessagePriority = "urgent" | "high" | "normal" | "low";
export type MessageState = "open" | "resolved" | "withdrawn";
export type MessageCompletionPolicy = "source" | "acknowledge";
export type EffectiveDisposition = "unread" | "read" | "snoozed" | "acknowledged";

export interface Message {
  readonly schema: "oc.message/1";
  readonly message_id: string;
  readonly ref: string;
  readonly recipient_ref: string;
  readonly producer_id: string;
  readonly source_event_key: string;
  readonly message_type: string;
  readonly kind: MessageKind;
  readonly priority: MessagePriority;
  readonly summary: string;
  readonly instruction: string;
  readonly subject_refs: readonly string[];
  readonly evidence_refs: readonly string[];
  readonly completion_policy: MessageCompletionPolicy;
  readonly state: MessageState;
  readonly occurred_at: string;
  readonly received_at: string;
  readonly resolved_at: string | null;
  readonly withdrawn_at: string | null;
  readonly withdraw_reason: string | null;
  readonly revision: number;
  readonly payload_digest: string;
}

export interface MessageDisposition {
  readonly schema: "oc.message-disposition/1";
  readonly message_ref: string;
  readonly principal_ref: string;
  readonly read_at: string | null;
  readonly snoozed_until: string | null;
  readonly acknowledged_at: string | null;
  readonly updated_at: string;
  readonly revision: number;
}

export interface MessageView {
  readonly schema: "oc.message-view/1";
  readonly message: Message;
  readonly disposition: MessageDisposition | null;
  readonly effective_disposition: EffectiveDisposition;
  readonly observed_at: string;
}

export interface MessagePage {
  readonly ok: true;
  readonly schema: "oc.message-page/1";
  readonly messages: readonly MessageView[];
  readonly next_cursor: string | null;
  readonly source: { readonly ok: true; readonly state: "ready"; readonly owner: "message" };
}

export interface MessageCommandResult extends MessageView {
  readonly ok: true;
  readonly changed: boolean;
  readonly replayed: boolean;
  readonly receipt_ref: string;
}
