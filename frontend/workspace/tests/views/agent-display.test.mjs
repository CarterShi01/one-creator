import assert from "node:assert/strict";
import test from "node:test";

import { agentDisplayNames, agentKindLabel, agentKindNames } from "../../src/query/views/agent-display.ts";

const agent = (agent_key, label, machine_label, kind = "claude-code") => ({
  agent_key, label, agent: kind, machine_label, projects: [], state: "needs_reminder",
  wake_level: "human", last_seen_at: null, idle_seconds: null,
});

test("directory ids and names always render as the same product name", () => {
  const names = agentKindNames([{ id: "claude-code", name: "Claude Code", verified: true, roles: [], connect: null, hosting: null, resident: null }]);
  assert.equal(agentKindLabel(agent("a", "Claude", "Laptop", "claude-code"), names), "Claude Code");
  assert.equal(agentKindLabel(agent("b", "Claude", "Laptop", "CLAUDE CODE"), names), "Claude Code");
});

test("duplicate names use machines, then stable connection numbers, without internal ids", () => {
  const names = agentDisplayNames([
    agent("oauth-secret-b", "Claude Code", "Workstation"),
    agent("oauth-secret-a", "Claude Code", "Linux"),
    agent("oauth-secret-d", "Codex", undefined, "codex"),
    agent("oauth-secret-c", "Codex", undefined, "codex"),
  ]);
  assert.equal(names.get("oauth-secret-a"), "Claude Code · Linux");
  assert.equal(names.get("oauth-secret-b"), "Claude Code · Workstation");
  assert.equal(names.get("oauth-secret-c"), "Codex · 连接 1");
  assert.equal(names.get("oauth-secret-d"), "Codex · 连接 2");
  assert.equal([...names.values()].some((name) => name.includes("oauth-secret")), false);
});
