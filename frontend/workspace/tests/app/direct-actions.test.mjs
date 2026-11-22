import assert from "node:assert/strict";
import test from "node:test";

import {
  BUILTIN_DIRECT_ACTIONS, confirmAndCall, directActionHandler, knowsCommand, navigateHandler, projectHistoryHref,
  registerDirectActions, runDirectAction,
} from "../../src/surfaces/resource/direct-actions.ts";
import { commandDetail, registerCommands } from "../../src/app/commands.ts";

function context(overrides = {}) {
  const seen = { navigated: [], notices: [], confirms: [] };
  return {
    seen,
    value: {
      module: "project", target: { kind: "project", id: "site" },
      navigate: (href) => seen.navigated.push(href),
      confirm: async (request) => { seen.confirms.push(request.title); return overrides.answer ?? true; },
      open: () => {}, notify: (text, failed = false) => seen.notices.push([text, failed]),
      ...overrides.value,
    },
  };
}

test("a command is known only while a handler is registered, and unregistering restores the previous owner", async () => {
  assert.equal(knowsCommand("fixture.run"), false);
  let calls = [];
  const first = registerDirectActions("a", { "fixture.run": () => { calls.push("a"); } });
  const second = registerDirectActions("b", { "fixture.run": () => { calls.push("b"); } });
  assert.equal(knowsCommand("fixture.run"), true);
  assert.equal(await runDirectAction("fixture.run", context().value), true);
  second();
  assert.equal(await runDirectAction("fixture.run", context().value), true);
  first();
  assert.equal(knowsCommand("fixture.run"), false);
  assert.equal(await runDirectAction("fixture.run", context().value), false);
  assert.deepEqual(calls, ["b", "a"]);
  assert.throws(() => registerDirectActions("x", { "Bad Command": () => {} }));
});

test("navigate handler goes to the computed address; project history opens the project folder", async () => {
  const { seen, value } = context();
  await navigateHandler(projectHistoryHref)(value);
  assert.deepEqual(seen.navigated, ["/cockpit?v=system&system=files&path=projects/site"]);
  assert.equal(projectHistoryHref(undefined), null);
  assert.equal(typeof BUILTIN_DIRECT_ACTIONS["project.history"], "function");
  const stop = registerDirectActions("template", BUILTIN_DIRECT_ACTIONS);
  assert.equal(directActionHandler("project.history"), BUILTIN_DIRECT_ACTIONS["project.history"]);
  stop();
});

test("confirm-and-call asks first, calls once, and reports success or the server's message", async () => {
  const calls = [];
  const handler = confirmAndCall({
    confirm: (target) => ({ title: `归档「${target.id}」？`, body: "" }),
    call: async (target) => { calls.push(target.id); if (target.id === "bad") throw new Error("项目正在使用"); },
    done: "已归档",
  });
  const declined = context({ answer: false });
  await handler(declined.value);
  assert.deepEqual(calls, []);
  const ok = context();
  await handler(ok.value);
  assert.deepEqual(ok.seen.confirms, ["归档「site」？"]);
  assert.deepEqual(ok.seen.notices, [["已归档", false]]);
  const bad = context({ value: { target: { kind: "project", id: "bad" } } });
  await handler(bad.value);
  assert.deepEqual(bad.seen.notices, [["项目正在使用", true]]);
  assert.deepEqual(calls, ["site", "bad"]);
});

test("palette detail is kept beside a command but never published as metadata", () => {
  const stop = registerCommands("fixture-ribbon", [{ id: "action.project/save", label: "记下对话", group: "surface", detail: "复制给 Agent", run: () => {} }]);
  assert.equal(commandDetail("action.project/save"), "复制给 Agent");
  stop();
  assert.equal(commandDetail("action.project/save"), undefined);
});
