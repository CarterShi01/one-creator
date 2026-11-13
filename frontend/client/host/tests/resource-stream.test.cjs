"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createResourceStream } = require("../lib/resource-stream.cjs");

async function fixture() {
  const sources = [], notices = [], logs = [], scheduled = [];
  let connection = { origin: "https://oc.invalid", token: "fixture-private-device-token", epoch: 1 };
  class Source {
    constructor(url, options) { this.url = url; this.options = options; this.listeners = new Map(); this.closed = false; sources.push(this); }
    addEventListener(name, callback) { this.listeners.set(name, callback); }
    close() { this.closed = true; }
    emit(name, value, id = "") { this.listeners.get(name)?.({ data: JSON.stringify(value), lastEventId: id }); }
    error(code = 0) { this.listeners.get("error")?.({ code }); }
  }
  const stream = await createResourceStream({
    EventSource: Source, getConnection: async () => connection,
    fetch: async (url, init) => ({ url, init }),
    onNotice: (notice) => notices.push(notice), log: (...args) => logs.push(args),
    setTimeout: (callback, delay) => { const timer = { callback, delay }; scheduled.push(timer); return timer; },
    clearTimeout: (timer) => { timer.canceled = true; }, random: () => .5,
  });
  await stream.sync();
  return { stream, sources, notices, logs, scheduled, setConnection(value) { connection = value; } };
}

test("one main-process connection serves repeated observers and captures the credential privately", async () => {
  const f = await fixture();
  await Promise.all([f.stream.sync(), f.stream.sync(), f.stream.sync()]);
  assert.equal(f.sources.length, 1);
  const response = await f.sources[0].options.fetch("https://oc.invalid/v1/changes", {});
  assert.equal(response.init.headers.get("authorization"), "Bearer fixture-private-device-token");
  assert.equal(response.init.credentials, "omit");
  assert.equal(response.init.redirect, "manual");
  assert.match(response.init.headers.get("x-request-id"), /^[a-f0-9-]{36}$/);
  assert.doesNotMatch(JSON.stringify(f.notices), /private-device-token/);
  await assert.rejects(f.sources[0].options.fetch("https://elsewhere.invalid/v1/changes", {}), /Untrusted/);
  f.stream.close();
});

test("ready refreshes once and changes forward only closed metadata", async () => {
  const f = await fixture(), source = f.sources[0];
  source.emit("ready", { sequence: 0 });
  source.emit("change", { resource: "message", id: "message://msg_1", sequence: 1 }, "1");
  assert.equal(f.stream.state.state, "live");
  assert.equal(f.notices.filter((notice) => notice.type === "reset").length, 1);
  assert.deepEqual(f.notices.at(-1), {
    type: "change", change: { resource: "message", id: "message://msg_1", sequence: 1 }, epoch: 1,
  });
  source.emit("change", { resource: "message", id: "msg_2", sequence: 2, body: "not forwarded" }, "2");
  assert.equal(f.stream.state.state, "degraded");
  assert.doesNotMatch(JSON.stringify(f.notices), /not forwarded/);
  f.stream.close();
});

test("sequence gaps trigger bounded reconnect and fresh ready instead of partial replay", async () => {
  const f = await fixture(), first = f.sources[0];
  first.emit("ready", { sequence: 0 });
  first.emit("change", { resource: "work", id: "1", sequence: 3 }, "3");
  assert.equal(first.closed, true);
  assert.equal(f.scheduled[0].delay, 1000);
  f.scheduled[0].callback();
  await new Promise(setImmediate);
  const second = f.sources[1];
  second.emit("ready", { sequence: 0 });
  second.emit("change", { resource: "work", id: "1", sequence: 1 }, "1");
  assert.equal(f.notices.filter((notice) => notice.type === "reset").length, 2);
  assert.equal(f.notices.filter((notice) => notice.type === "change").length, 1);
  f.stream.close();
});

test("account/server epochs discard old frames and never reuse an old credential", async () => {
  const f = await fixture(), old = f.sources[0];
  old.emit("ready", { sequence: 0 });
  f.setConnection({ origin: "https://other.invalid", token: "other-private-device-token", epoch: 2 });
  await f.stream.sync();
  old.emit("change", { resource: "message", id: "private-old-account", sequence: 1 }, "1");
  assert.equal(old.closed, true);
  assert.equal(f.notices.filter((notice) => notice.type === "change").length, 0);
  await assert.rejects(old.options.fetch("https://oc.invalid/v1/changes", {}), /context changed/);
  const current = f.sources[1];
  const response = await current.options.fetch(current.url, {});
  assert.equal(response.init.headers.get("authorization"), "Bearer other-private-device-token");
  f.stream.close();
});

test("a token echo and malformed envelopes never reach renderer or diagnostic logs", async () => {
  const f = await fixture(), source = f.sources[0];
  source.emit("ready", { sequence: 0 });
  source.emit("change", { resource: "account", id: "fixture-private-device-token", sequence: 1 }, "1");
  assert.equal(f.stream.state.state, "degraded");
  assert.doesNotMatch(JSON.stringify([f.notices, f.logs]), /fixture-private-device-token/);
  f.stream.close();
});

test("reset, signout, and quit close the socket and pending reconnect", async () => {
  const f = await fixture(), source = f.sources[0];
  source.emit("ready", { sequence: 0 });
  source.emit("reset", { reason: "source_unavailable" });
  assert.equal(f.stream.state.state, "degraded");
  f.setConnection(null);
  await f.stream.sync();
  assert.equal(f.stream.state.state, "idle");
  assert.equal(f.scheduled[0].canceled, true);
  f.stream.close();
  f.scheduled[0].callback();
  await new Promise(setImmediate);
  assert.equal(f.sources.length, 1);
});
