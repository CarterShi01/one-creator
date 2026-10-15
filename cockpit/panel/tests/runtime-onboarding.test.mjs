import { test } from "node:test";
import assert from "node:assert/strict";
import { onboardingSetup } from "../dist/panel/src/runtime-onboarding.js";

test("installation commands use configured public origins, not credentials or request input", () => {
  assert.deepEqual(onboardingSetup("https://oc.test/", "https://runtime.test/"), {
    bootstrap_command: "curl -fsSL 'https://oc.test/oc' | bash",
    windows_claude_command: "irm 'https://oc.test/oc.ps1' | iex",
    connect_command: '"$HOME/.local/bin/oc" connect --server \'https://runtime.test\'',
    provider_url: "https://runtime.test",
    managed_agent_launchers: [
      { agent: "pi", label: "Pi", command: "oc agent pi", resume_command: "oc agent pi --resume" },
      { agent: "codex", label: "Codex", command: "oc agent codex", resume_command: "oc agent codex --resume" },
      { agent: "claude", label: "Claude", command: "oc agent claude", resume_command: "oc agent claude --resume" },
    ],
  });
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
