import assert from "node:assert/strict";
import test from "node:test";

import { messagePage, messageView } from "../../src/query/views/messages.ts";

const message = {
  schema: "oc.message/1", message_id: "msg_0123456789abcdef01234567",
  ref: "message://msg_0123456789abcdef01234567", recipient_ref: "principal://carter",
  producer_id: "automation.prefect", source_event_key: "blocked:1",
  message_type: "automation.attempt.blocked", kind: "action_required", priority: "high",
  summary: "Task blocked", instruction: "Inspect owner facts", subject_refs: ["task://demo/1"],
  evidence_refs: ["automation://attempt/1"], completion_policy: "source", state: "open",
  occurred_at: "2026-09-21T10:00:00Z", received_at: "2026-09-21T10:00:00Z",
  resolved_at: null, withdrawn_at: null, withdraw_reason: null, revision: 1,
  payload_digest: "a".repeat(64),
};
const view = { schema: "oc.message-view/1", message, disposition: null,
  effective_disposition: "unread", observed_at: "2026-09-21T10:00:00Z" };

test("Message relay preserves the canonical shared DTO", () => {
  assert.equal(messageView(view).message.ref, message.ref);
  const page = messagePage({ ok: true, schema: "oc.message-page/1", messages: [view],
    next_cursor: null, source: { ok: true, state: "ready", owner: "message" } });
  assert.deepEqual(page.messages[0], view);
});

test("Message relay rejects non-canonical identity", () => {
  assert.throws(() => messageView({ ...view, message: { ...message, ref: "message://wrong" } }));
});
