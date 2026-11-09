import { test } from "node:test";
import assert from "node:assert/strict";
import { enrolledMachines, onboardingSetup, optionalAdapterCatalog } from "../../src/query/views/runtime-onboarding.ts";

test("catalog outage preserves setup commands without inventing adapter support", async () => {
  const adapters = await optionalAdapterCatalog(async () => { throw new Error("unavailable"); });
  const setup = onboardingSetup("https://oc.example.test", "https://provider.example.test", adapters);
  assert.ok(setup.connect_command);
  assert.deepEqual(setup.managed_agent_launchers, []);
  assert.deepEqual(await optionalAdapterCatalog(async () => ({ adapters: "invalid" })), []);
});

const OC = "https://oc.test";
const RUNTIME = "https://runtime.test";
const MINE = "machine://desktop-1a2b";

function host(machineRef, extra = {}) {
  return {
    ref: "host-1", name: "Desktop", online: true, status: "online",
    observed_at: "2026-10-22T00:00:00Z", machine_ref: machineRef, checks: [], ...extra,
  };
}

function client(extra = {}) {
  return { kind: "client", revoked: false, machine_ref: MINE, last_seen: null, ...extra };
}

test("installation commands use configured public origins, not credentials or request input", () => {
  const setup = onboardingSetup("https://oc.test/", "https://runtime.test/");
  assert.equal(setup.agent_setup_url, "https://oc.test/setup");
  assert.match(setup.agent_instruction, /https:\/\/oc.test\/api\/setup/);
  assert.match(setup.agent_instruction, /--mcp-only/);
  const { agent_setup_url, agent_instruction, ...legacy } = setup;
  assert.deepEqual(legacy, {
    bootstrap_command: "curl -fsSL 'https://oc.test/oc' | bash",
    windows_claude_command: "irm 'https://oc.test/oc.ps1' | iex",
    connect_command: '"$HOME/.local/bin/oc" connect --server \'https://runtime.test\'',
    provider_url: "https://runtime.test",
    managed_agent_launchers: [],
  });
});

test("Agent instructions use only a canonical selected OC origin, never a hardcoded public instance", () => {
  assert.equal(onboardingSetup("https://another.example.test", RUNTIME).agent_setup_url,
    "https://another.example.test/setup");
  for (const value of ["https://oc.test/a'b", "https://oc.test/path", "https://oc.test?token=x"]) {
    assert.equal(onboardingSetup(value, RUNTIME).agent_instruction, null);
  }
});

test("launchers are supplied by the shared adapter catalog, not an engine allowlist in the panel", () => {
  const custom = [{ agent: "example-agent", label: "Example", command: "oc agent example-agent", resume_command: "oc agent example-agent --resume" }];
  assert.deepEqual(onboardingSetup(OC, RUNTIME, custom).managed_agent_launchers, custom);
  assert.notEqual(onboardingSetup(OC, RUNTIME, custom).managed_agent_launchers[0], custom[0]);
});

test("missing or unsafe deployment URLs fail closed independently", () => {
  for (const invalid of ["", "file:///tmp/oc", "https://user:token@oc.test", "https://oc.test/?secret=x", "https://oc.test/#x", "https://oc.test/\nwhoami"]) {
    assert.equal(onboardingSetup(invalid, "https://runtime.test").bootstrap_command, null);
    assert.equal(onboardingSetup(invalid, "https://runtime.test").windows_claude_command, null);
    assert.equal(onboardingSetup("https://oc.test", invalid).connect_command, null);
  }
});

test("shell metacharacters in trusted configuration are quoted", () => {
  const result = onboardingSetup("https://oc.test/a'b", "https://runtime.test/$evil");
  assert.equal(result.bootstrap_command, "curl -fsSL 'https://oc.test/a'\\''b/oc' | bash");
  assert.equal(result.windows_claude_command, "irm 'https://oc.test/a''b/oc.ps1' | iex");
  assert.match(result.connect_command, /'https:\/\/runtime.test\/\$evil'$/);
});

test("an admitted machine with no Host is offered enablement, carrying its own --machine", () => {
  const [machine] = enrolledMachines([client()], [], true, OC, RUNTIME);
  assert.equal(machine.machine_ref, MINE);
  assert.equal(machine.resident_state, "not-enabled");
  assert.equal(machine.host_ref, null);
  assert.equal(machine.online, null);
  assert.match(machine.enable_prompt, /https:\/\/oc\.test\/setup#resident/);
  assert.match(machine.enable_prompt, /machine:\/\/desktop-1a2b/);
  assert.match(machine.enable_prompt, /单独明确同意/);
  assert.equal(machine.enable_command,
    `"$HOME/.local/bin/oc" connect --server 'https://runtime.test' --machine '${MINE}'`);
});

test("a Host linked to the machine reads as enabled and carries its observation", () => {
  const [machine] = enrolledMachines([client()], [host(MINE)], true, OC, RUNTIME);
  assert.equal(machine.resident_state, "enabled");
  assert.equal(machine.host_ref, "host-1");
  assert.equal(machine.online, true);
  assert.equal(machine.label, "Desktop");
});

test("an unreadable Provider is unknown, never not-enabled", () => {
  const [machine] = enrolledMachines([client()], [], false, OC, RUNTIME);
  assert.equal(machine.resident_state, "unknown");
  assert.equal(machine.online, null);
});

test("revoked, non-client and unparsable rows are not admitted machines", () => {
  for (const row of [
    client({ revoked: true }),
    client({ kind: "cc" }),
    client({ machine_ref: null }),
    client({ machine_ref: "machine://UPPER" }),
    client({ machine_ref: "desktop-1a2b" }),
    client({ machine_ref: "machine://a'b; rm -rf /" }),
  ]) {
    assert.deepEqual(enrolledMachines([row], [], true, OC, RUNTIME), []);
  }
});

test("repeated admissions collapse to one machine and keep the newest activity", () => {
  const rows = enrolledMachines([
    client({ last_seen: "2026-10-01T00:00:00Z" }),
    client({ last_seen: "2026-10-22T00:00:00Z" }),
    client({ machine_ref: "machine://laptop-9z" }),
  ], [], true, OC, RUNTIME);
  assert.deepEqual(rows.map((row) => row.machine_ref), ["machine://desktop-1a2b", "machine://laptop-9z"]);
  assert.equal(rows[0].last_seen, "2026-10-22T00:00:00Z");
});

test("a Host whose machine link is missing never attaches to another machine", () => {
  const [machine] = enrolledMachines([client()], [host(null), host("machine://other")], true, OC, RUNTIME);
  assert.equal(machine.resident_state, "not-enabled");
  assert.equal(machine.host_ref, null);
});

test("an unconfigured deployment URL fails each command closed, keeping the machine listed", () => {
  const [machine] = enrolledMachines([client()], [], true, "", "");
  assert.equal(machine.machine_ref, MINE);
  assert.equal(machine.enable_prompt, null);
  assert.equal(machine.enable_command, null);
});
