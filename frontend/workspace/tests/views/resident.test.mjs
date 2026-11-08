import assert from "node:assert/strict";
import test from "node:test";

import {
  acceptResidentAutomationAction,
  residentActionCall,
  residentAutomation,
  residentAutomationPage,
  residentConnectionsPage,
  residentRunOutput,
  residentRunPage,
  validResidentRef,
} from "../../src/query/views/resident.ts";

const provider = {
  ref: "resident-provider://hermes", kind: "hermes", display_name: "Hermes",
  state: "ready", control_mode: "api-managed", offers: ["automation.schedule"],
  supported_actions: ["read", "manage-automations"],
  freshness: { state: "fresh", ttl_seconds: 60 },
};
const summary = {
  ref: "resident-automation://hermes/daily", provider_ref: provider.ref,
  name: "Daily", state: "enabled", enabled: true,
  trigger: { type: "schedule", expression: "@daily", display: "每天" },
  instruction_available: true, revision: "rev-1", control_mode: "api-managed",
  supported_actions: ["read", "update", "pause", "delete", "start-run"],
  freshness: { state: "fresh", ttl_seconds: 60 },
};

test("Resident browser projections preserve provider-neutral refs and bounded facts", () => {
  const page = residentAutomationPage(
    { providers: [provider], observed_at: "2026-10-27T00:00:00Z" },
    { automations: [summary], sources: [{ provider_ref: provider.ref, ok: true }] },
  );
  assert.equal(page.schema, "oc.resident-automation-page/1");
  assert.equal(page.providers[0].display_name, "Hermes");
  assert.equal(page.automations[0].ref, summary.ref);

  const detail = residentAutomation({ automation: {
    ...summary, instruction: "Summarize", instruction_kind: "agent",
    context_refs: ["project://one-creator"], output_policy: { mode: "local", secret: { token: "drop" } },
    runtime_overrides: { model: "codex", skills: ["reflection"] },
  } });
  assert.equal(detail.instruction, "Summarize");
  assert.deepEqual(detail.output_policy, { mode: "local" });

  const runs = residentRunPage({ runs: [{
    ref: "resident-run://hermes/daily/run-1", automation_ref: summary.ref,
    provider_ref: provider.ref, state: "succeeded", observed_at: "2026-10-27T00:01:00Z",
    output_available: true, outputs: [{ ref: "primary", kind: "text" }],
    usage: { total_tokens: 12 }, supported_actions: ["read-output"],
    freshness: { state: "fresh" },
  }], total: 1, offset: 0 }, summary.ref);
  assert.equal(runs.runs[0].state, "succeeded");
  assert.equal(residentRunOutput({ ok: true, run_ref: runs.runs[0].ref,
    content: "done", truncated: false, usage: {} }).content, "done");

  const connections = residentConnectionsPage({ providers: [provider] }, { connections: [{
    ref: "resident-connection://hermes/mail", provider_ref: provider.ref,
    name: "Mail", kind: "email", direction: "inbound", state: "connected",
    description: "Inbox", control_mode: "api-managed", supported_actions: ["read"],
    freshness: { state: "fresh" },
  }] });
  assert.equal(connections.connections[0].name, "Mail");
});

test("Resident actions are closed and translate to the Human HTTP contract", () => {
  assert.equal(validResidentRef("resident-automation://hermes/a%2Fb", "resident-automation"), true);
  assert.equal(validResidentRef("resident-automation://hermes/a/b", "resident-automation"), false);
  assert.equal(acceptResidentAutomationAction({ action: "delete", automation_ref: summary.ref,
    expected_revision: "rev-1", surprise: true }).ok, false);
  const accepted = acceptResidentAutomationAction({
    action: "create", provider_ref: provider.ref, name: "Daily", instruction: "Summarize",
    schedule: "@daily", output_mode: "local", model: "",
  });
  assert.equal(accepted.ok, true);
  const call = residentActionCall(accepted.value, "idem-1");
  assert.equal(call.path, "/v1/resident/automations");
  assert.equal(call.body.provider_ref, provider.ref);
  assert.deepEqual(call.body.runtime_overrides, { model: "" });
});
