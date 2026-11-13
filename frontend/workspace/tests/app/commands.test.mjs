import assert from "node:assert/strict";
import test from "node:test";
import { commandMetadata, executeCommand, registerCommands, shortcutMatches } from "../../src/app/commands.ts";
import { connectionState, updateConnectionState } from "../../src/query/connection-state.ts";

test("one command descriptor supplies availability and execution and unregisters with its surface", async () => {
  let allowed = true, calls = 0;
  const stop = registerCommands("fixture", [{
    id: "fixture.inspect", label: "重新读取", group: "surface", shortcut: "Mod+I",
    available: () => allowed, run: () => { calls++; },
  }]);
  assert.equal(commandMetadata().find((command) => command.id === "fixture.inspect").enabled, true);
  assert.equal(await executeCommand("fixture.inspect"), true);
  allowed = false;
  assert.equal(await executeCommand("fixture.inspect"), false);
  assert.equal(calls, 1);
  assert.ok(connectionState().actionError);
  stop();
  assert.equal(commandMetadata().some((command) => command.id === "fixture.inspect"), false);
  updateConnectionState({ actionError: null });
});

test("duplicate identifiers and control-bearing labels are explicit programmer errors", () => {
  const command = { id: "fixture.unique", label: "确认", group: "surface", run() {} };
  const stop = registerCommands("first", [command]);
  assert.throws(() => registerCommands("second", [command]), /重复/);
  assert.throws(() => registerCommands("bad", [{ ...command, id: "fixture.bad", label: "bad\nlabel" }]), /无效/);
  stop();
});

test("shortcuts match the complete modifier set instead of capturing unrelated typing", () => {
  const event = { key: "k", ctrlKey: true, metaKey: false, altKey: false, shiftKey: false };
  assert.equal(shortcutMatches("Mod+K", event), true);
  assert.equal(shortcutMatches("Mod+K", { ...event, key: "K", ctrlKey: false, metaKey: true }), true);
  assert.equal(shortcutMatches("Mod+K", { ...event, altKey: true }), false);
  assert.equal(shortcutMatches("Mod+K", { ...event, ctrlKey: false }), false);
  assert.equal(shortcutMatches("Mod+Shift+K", { ...event, shiftKey: true }), true);
});
