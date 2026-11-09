import { test } from "node:test";
import assert from "node:assert/strict";
import { agentCenterPage } from "../../src/query/views/agent-center.ts";

function runtime(extra = {}) {
  return {
    schema_version: "oc.runtime-center/3", observed_at: "2026-11-04T10:00:00Z",
    partial: false, summary: {}, worker: {}, sources: {}, projects: [], runners: [],
    team: { profiles: [], hands: [] }, resources: { agents: [], hosts: [], harnesses: [] },
    attempts: [], sessions: [], session_next_cursor: null, ...extra,
  };
}

function connections(extra = {}) {
  return {
    schema_version: "oc.runtime-onboarding/1", inventory_scope: "oc_configured_provider",
    availability: "available", observed_at: "2026-11-04T10:01:00Z",
    owner_ref: "principal://founder", hosts: [], machines: [],
    setup: { bootstrap_command: null, windows_claude_command: null, connect_command: null,
      provider_url: null, managed_agent_launchers: [] }, ...extra,
  };
}

test("Agent Center keeps Runtime and Connection authorities nested", () => {
  const runtimePage = runtime();
  const connectionPage = connections();
  const page = agentCenterPage(runtimePage, connectionPage);
  assert.equal(page.schema_version, "oc.agent-center/1");
  assert.equal(page.observed_at, "2026-11-04T10:01:00Z");
  assert.equal(page.runtime, runtimePage);
  assert.equal(page.connections, connectionPage);
});

test("Agent Center remains self-contained when connection observation is unavailable", () => {
  const page = agentCenterPage(runtime(), connections({
    availability: "unavailable", observed_at: null, machines: null,
    error: { code: "runtime_onboarding_unavailable", message: "Provider unavailable" },
  }));
  assert.equal(page.observed_at, "2026-11-04T10:00:00Z");
  assert.equal(page.connections.availability, "unavailable");
  assert.equal(page.connections.machines, null);
});
