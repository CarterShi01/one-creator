import assert from "node:assert/strict";
import test from "node:test";

import { founderSignals, relatedFounderSignals } from "../dist/panel/src/founder-signals.js";

const signal = {
  signal_id: "fs_1", producer_id: "automation.prefect",
  source_event_id: "waiting:a:e", signal_type: "automation.hitl.waiting",
  mode: "action_required", blocking: true, group: "workflow", severity: "critical",
  summary: "Task #42 的自动执行正在等你回答", guide: "进入现场回答。",
  evidence_ref: { label: "Task #42", href: "/?task=42" },
  action_ref: { label: "进入执行现场", href: "/?v=workbench" },
  subject_refs: ["project://demo", "automation://attempt/a"],
  resolution: "source", occurred_at: "2026-09-06T03:00:00Z",
};

test("FounderSignal maps explicit actionability and exact subjects", () => {
  const projection = founderSignals({
    schema: "oc.founder-signal-overview/1", observed_at: "2026-09-06T03:01:00Z",
    source: { ok: true, state: "ready" }, signals: [signal],
  });
  assert.equal(projection.messages[0].mode, "action_required");
  assert.equal(projection.messages[0].blocking, true);
  assert.equal(relatedFounderSignals(projection.messages, "project", "demo").length, 1);
  assert.equal(relatedFounderSignals(projection.messages, "project", "other").length, 0);
});
