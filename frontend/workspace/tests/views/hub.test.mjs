import assert from "node:assert/strict";
import test from "node:test";

import { canonicalizeRoute, resolveSurface } from "@frontend/frontend-core";
import { messageHref, messageTarget } from "../../src/query/message-navigation.ts";
import { agoLabel, decisionSentence } from "../../src/surfaces/automation/hub-labels.ts";

const message = (patch) => ({
  schema: "oc.message/1", message_id: "msg_0123456789abcdef01234567", ref: "message://msg_0123456789abcdef01234567",
  producer_id: "work.dispatch", message_type: "work.lease.waiting", state: "open", kind: "action_required",
  subject_refs: [], evidence_refs: [], ...patch,
});

test("a message opens where its matter is settled, never the message list", () => {
  assert.deepEqual(messageTarget(message({ subject_refs: ["project://site", "work://task/7", "task://lease/l1"] })),
    { href: "/cockpit?v=work&work_view=dag&task=7", label: "去回答问题" });
  assert.deepEqual(messageTarget(message({ producer_id: "work.changes", message_type: "work.change", subject_refs: ["work://task/9"] })),
    { href: "/cockpit?v=work&work_view=dag&task=9", label: "查看任务" });
  assert.deepEqual(messageTarget(message({ producer_id: "project.changes", message_type: "project.change", subject_refs: ["project://site"] })),
    { href: "/cockpit?v=projects&obj=project%3Asite", label: "查看项目" });
  assert.deepEqual(messageTarget(message({
    producer_id: "project.knowledge-promotion", message_type: "project.knowledge-promotion.pending",
    subject_refs: ["project://site", "project-knowledge://p1"],
  })), { href: "/cockpit?v=projects&obj=project%3Asite&ptab=content&content_view=review", label: "去确认" });
  assert.equal(messageTarget(message({ producer_id: "team.changes", message_type: "team.change", subject_refs: ["oc-app://team"] })).href, "/cockpit?v=team");
  assert.equal(messageTarget(message({ producer_id: "operations.health", message_type: "operations.component.red", subject_refs: ["operations://component/db"] })).href,
    "/cockpit?v=onboarding&system=health");
  // Outside content has nothing in OC to open; the bell falls back to the message itself.
  assert.equal(messageTarget(message({ producer_id: "information.ingress", message_type: "information.event.received", subject_refs: ["information://event/e1"] })), null);
  for (const href of [messageHref("msg_0123456789abcdef01234567"), "/cockpit?v=projects&obj=project%3Asite&ptab=content&content_view=review"]) {
    assert.equal(canonicalizeRoute(href).href, href, "targets are canonical routes");
  }
  assert.equal(resolveSurface(messageHref("msg_0123456789abcdef01234567")).surfaceId, "automation.messages");
});

test("a decision reads as one plain sentence that names who made it", () => {
  const decision = (patch) => ({
    outcome: "relay", note: "", confirm: "", actor: { kind: "router", client_id: "oc-hand-muse", label: "Muse" }, ...patch,
  });
  assert.equal(decisionSentence(decision({ note: "已告诉你数据库变红" })), "中控（Muse）：转达给你。已告诉你数据库变红");
  assert.equal(decisionSentence(decision({ outcome: "open_work", confirm: "pending" })), "中控（Muse）：建了任务，等你确认");
  assert.equal(decisionSentence(decision({ outcome: "ignore", actor: { kind: "person", client_id: "", label: "" } })), "你：不处理");
  const now = Date.parse("2026-11-13T10:00:00Z");
  assert.equal(agoLabel(null, now), "从未");
  assert.equal(agoLabel("2026-11-13T09:59:30Z", now), "刚刚");
  assert.equal(agoLabel("2026-11-13T09:20:00Z", now), "40 分钟前");
  assert.equal(agoLabel("2026-11-12T10:00:00Z", now), "1 天前");
});
