"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createConnectionHeartbeat, probeLive } = require("../lib/connection-heartbeat.cjs");

function harness(initial, { live = true, origin = "https://oc.example", busy = false } = {}) {
  const calls = { probe: 0, refresh: 0 };
  const world = { state: initial, origin, busy, live };
  const beat = createConnectionHeartbeat({
    state: () => world.state, origin: () => world.origin, busy: () => world.busy,
    probe: async () => { calls.probe += 1; return world.live; },
    refresh: async () => { calls.refresh += 1; },
  });
  return { beat, calls, world };
}

const viewer = (phase) => ({ mode: "join", endpoint: "https://oc.example", phase, viewerOnly: true, agents: [] });

test("a steady viewer connection never spawns the runtime", async () => {
  for (const [phase, live] of [["ready", true], ["offline", false]]) {
    const { beat, calls } = harness(viewer(phase), { live });
    assert.equal(await beat(), "unchanged");
    assert.deepEqual(calls, { probe: 1, refresh: 0 });
  }
});

test("going offline or coming back is decided by the runtime's full status", async () => {
  for (const [phase, live] of [["ready", false], ["offline", true]]) {
    const { beat, calls } = harness(viewer(phase), { live });
    assert.equal(await beat(), "refreshed");
    assert.deepEqual(calls, { probe: 1, refresh: 1 });
  }
});

test("anything but a plain viewer state goes to the runtime unchanged", async () => {
  for (const state of [
    { ...viewer("ready"), viewerOnly: false },
    viewer("authorization-required"),
    viewer("error"),
  ]) {
    const { beat, calls } = harness(state);
    assert.equal(await beat(), "refreshed");
    assert.deepEqual(calls, { probe: 0, refresh: 1 });
  }
  const { beat, calls } = harness(viewer("ready"), { origin: null });
  assert.equal(await beat(), "refreshed");
  assert.deepEqual(calls, { probe: 0, refresh: 1 });
});

test("a state replaced or an operation started during the probe is left alone", async () => {
  const replaced = harness(viewer("ready"), { live: false });
  const pending = replaced.beat();
  replaced.world.state = viewer("ready"); // a mutation's fresh runtime state
  assert.equal(await pending, "superseded");
  assert.equal(replaced.calls.refresh, 0);
  const busy = harness(viewer("ready"), { live: false });
  const running = busy.beat();
  busy.world.busy = true;
  assert.equal(await running, "superseded");
  assert.equal(busy.calls.refresh, 0);
});

test("liveness follows the runtime's rule exactly", async () => {
  const answer = (status, body) => async () => ({ status, json: async () => body });
  assert.equal(await probeLive(answer(200, { ok: true, service: "oc-app" }), "https://oc"), true);
  for (const [status, body] of [
    [200, { ok: true, service: "other" }], [200, { ok: false, service: "oc-app" }],
    [200, null], [503, { ok: true, service: "oc-app" }], [302, {}],
  ]) assert.equal(await probeLive(answer(status, body), "https://oc"), false);
  assert.equal(await probeLive(async () => { throw new TypeError("net::ERR"); }, "https://oc"), false);
  const seen = [];
  await probeLive(async (url, init) => { seen.push([url, init.redirect]); return { status: 200, json: async () => ({}) }; }, "https://oc");
  assert.deepEqual(seen, [["https://oc/health/live", "manual"]]);
});
