"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createQueryPersistence } = require("../lib/query-persistence.cjs");

const server = "https://oc.example";
const identity = (account = "alice", revision = "account:1:0") => ({ server, account, revision });
function query(key, data, time = Date.now()) {
  return { queryKey: key, queryHash: JSON.stringify(key), state: { status: "success", data, dataUpdatedAt: time } };
}
function snapshot(account = "alice", extra = []) {
  return { buster: "oc.workspace-query/1", timestamp: Date.now(), clientState: { mutations: [], queries: [
    query(["deployment-probe", "principal"], { authed: true, login_required: true, principal: { id: account, kind: "account", permission_revision: 1, access_revision: 0 } }),
    ...extra,
  ] } };
}
async function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-query-cache-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const directory = path.join(root, "queries");
  const events = [];
  const sessions = new Map([[server, { account: "alice", token: "private-token" }]]);
  const options = { directory, getSession: (origin) => sessions.get(origin), onChange: (event) => events.push(event) };
  const cache = await createQueryPersistence(options);
  cache.setConnection(server);
  cache.confirm(identity());
  return { root, directory, events, sessions, cache, options };
}

test("main-process file cache survives restart and contains no device credential", async (t) => {
  const { directory, cache, options } = await fixture(t);
  const client = snapshot("alice", [query(["message", "list"], { content: "already read" })]);
  assert.equal(cache.persist(client, cache.state.epoch).accepted, true);
  const restarted = await createQueryPersistence(options);
  assert.equal(restarted.server, server);
  assert.deepEqual(restarted.restore().client, client);
  const files = fs.readdirSync(directory);
  assert.ok(files.some((name) => /^[a-f0-9]{64}\.json$/.test(name)));
  assert.doesNotMatch(files.map((name) => fs.readFileSync(path.join(directory, name), "utf8")).join(""), /private-token/);
});

test("multiple windows merge query entries without overwriting newer facts", async (t) => {
  const { cache } = await fixture(t);
  cache.persist(snapshot("alice", [query(["work", "task", "1"], { revision: 3 }, 300)]), cache.state.epoch);
  cache.persist(snapshot("alice", [
    query(["work", "task", "1"], { revision: 1 }, 100),
    query(["space", "project"], { title: "other window" }, 200),
  ]), cache.state.epoch);
  const queries = cache.restore().client.clientState.queries;
  assert.equal(queries.find((entry) => entry.queryKey[0] === "work").state.data.revision, 3);
  assert.equal(queries.find((entry) => entry.queryKey[0] === "space").state.data.title, "other window");
});

test("account, permission and server changes remove old files and reject delayed snapshots", async (t) => {
  const { cache, sessions, directory } = await fixture(t);
  const epoch = cache.state.epoch;
  cache.persist(snapshot(), epoch);
  cache.confirm(identity("alice", "account:2:0"));
  assert.equal(cache.restore().client, null);
  assert.deepEqual(cache.persist(snapshot(), epoch), { accepted: false, reason: "identity_changed" });
  sessions.set(server, { account: "bob", token: "private-token-b" });
  cache.clear();
  cache.confirm(identity("bob"));
  assert.throws(() => cache.persist(snapshot("alice"), cache.state.epoch), /不属于当前账户/);
  cache.persist(snapshot("bob"), cache.state.epoch);
  cache.setConnection("https://other.example");
  assert.equal(cache.restore().client, null);
  assert.equal(fs.readdirSync(directory).filter((name) => /^[a-f0-9]{64}\.json$/.test(name)).length, 0);
});

test("a missing or different saved session never restores another account's data", async (t) => {
  const { cache, sessions } = await fixture(t);
  cache.persist(snapshot(), cache.state.epoch);
  sessions.delete(server);
  assert.equal(cache.restore().client, null);
  assert.equal(cache.state.identity, null);
});

test("corrupt cache is reported and rebuilt only after fresh identity confirmation", async (t) => {
  const { cache, directory, options } = await fixture(t);
  cache.persist(snapshot(), cache.state.epoch);
  const file = fs.readdirSync(directory).find((name) => /^[a-f0-9]{64}\.json$/.test(name));
  fs.writeFileSync(path.join(directory, file), "{truncated");
  const reopened = await createQueryPersistence(options);
  assert.equal(reopened.restore().client, null);
  assert.ok(reopened.state.error);
  reopened.confirm(identity());
  assert.equal(reopened.state.error, null);
  assert.equal(reopened.persist(snapshot(), reopened.state.epoch).accepted, true);
});

test("pending mutations, failed queries, invalid origins and invalid epochs cannot enter the cache", async (t) => {
  const { cache } = await fixture(t);
  const mutation = snapshot();
  mutation.clientState.mutations.push({ state: "pending" });
  assert.throws(() => cache.persist(mutation, cache.state.epoch));
  const error = snapshot();
  error.clientState.queries[0].state.status = "error";
  assert.throws(() => cache.persist(error, cache.state.epoch));
  assert.throws(() => cache.confirm({ ...identity(), server: "https://oc.example/secret?token=private" }));
  assert.throws(() => cache.persist(snapshot(), "1"));
});

test("unavailable cache storage degrades explicitly without breaking server selection", async (t) => {
  const { root } = await fixture(t);
  const blocked = path.join(root, "blocked");
  fs.writeFileSync(blocked, "");
  const cache = await createQueryPersistence({ directory: blocked, getSession: () => ({ account: "alice" }) });
  assert.doesNotThrow(() => cache.setConnection(server));
  assert.doesNotThrow(() => cache.confirm(identity()));
  assert.equal(cache.restore().client, null);
  assert.ok(cache.restore().error);
  assert.throws(() => cache.persist(snapshot(), cache.state.epoch), /离线缓存暂不可用/);
});
