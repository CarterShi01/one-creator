"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { endpoint } = require("./policy.cjs");

const SCHEMA = "oc.query-cache/1";
const MAX_SNAPSHOT_BYTES = 128 * 1024 * 1024;
const message = "离线缓存暂不可用，联网内容仍可使用。请检查客户端数据目录的空间和权限。";

function cacheIdentity(value) {
  if (!value || typeof value !== "object" || typeof value.account !== "string"
      || !value.account || value.account.length > 256 || /[\x00-\x1f]/.test(value.account)
      || typeof value.revision !== "string" || value.revision.length > 256) throw new TypeError("缓存身份无效。");
  return { server: endpoint(value.server), account: value.account, revision: value.revision };
}

function cacheClient(value) {
  if (!value || typeof value !== "object" || typeof value.buster !== "string" || value.buster.length > 128
      || !Number.isFinite(value.timestamp) || !value.clientState
      || !Array.isArray(value.clientState.queries) || !Array.isArray(value.clientState.mutations)
      || value.clientState.mutations.length || value.clientState.queries.length > 10000) throw new TypeError("缓存内容无效。");
  for (const query of value.clientState.queries) {
    if (!query || !Array.isArray(query.queryKey) || typeof query.queryHash !== "string"
        || query.queryHash.length > 32768 || query.state?.status !== "success"
        || !Number.isFinite(query.state.dataUpdatedAt)) throw new TypeError("查询缓存无效。");
  }
  if (Buffer.byteLength(JSON.stringify(value)) > MAX_SNAPSHOT_BYTES) throw new RangeError("离线缓存超过本机保存上限。");
  return value;
}

function cachePrincipal(client) {
  const value = client.clientState.queries.find((query) =>
    query.queryKey[0] === "deployment-probe" && query.queryKey[1] === "principal")?.state.data;
  if (value?.principal && typeof value.principal.id === "string") return value.principal.id;
  return value?.login_required === false ? "public" : null;
}

function cacheRevision(client) {
  const probe = client.clientState.queries.find((query) =>
    query.queryKey[0] === "deployment-probe" && query.queryKey[1] === "principal")?.state.data;
  const actor = probe?.principal;
  return actor ? `${actor.kind ?? "account"}:${actor.permission_revision ?? 0}:${actor.access_revision ?? 0}` : "0";
}

async function createQueryPersistence({ directory, getSession, onChange = () => {}, log = () => {} }) {
  const [{ LowSync }, { JSONFileSync }] = await Promise.all([import("lowdb"), import("lowdb/node")]);
  const defaults = () => ({ schema: SCHEMA, server: null, identity: null, epoch: 0 });
  const disabled = `${directory}.disabled`;
  try { fs.mkdirSync(directory, { recursive: true, mode: 0o700 }); }
  catch (failure) {
    log("error", { event: "cache-error", error: failure instanceof Error ? failure.name : "Error" });
    const state = { epoch: 0, identity: null, error: message };
    let server = null;
    return {
      get state() { return state; }, get server() { return server; },
      setConnection(value) { server = value; state.epoch += 1; onChange({ ...state, kind: "clear", client: null }); },
      confirm(value) { state.identity = cacheIdentity(value); onChange({ ...state, kind: "scope", client: null }); },
      restore() { return { ...state, client: null }; },
      persist() { throw new Error(message); },
      clear() { state.identity = null; state.epoch += 1; onChange({ ...state, kind: "clear", client: null }); },
    };
  }
  const index = new LowSync(new JSONFileSync(path.join(directory, "index.json")), defaults());
  let error = null;
  let database = null;
  const report = (failure) => {
    error = message;
    log("error", { event: "cache-error", error: failure instanceof Error ? failure.name : "Error" });
    try { fs.writeFileSync(disabled, "disabled", { mode: 0o600 }); }
    catch { log("error", { event: "cache-error", error: "Error" }); }
  };
  try {
    index.read();
    if (index.data.schema !== SCHEMA || !Number.isSafeInteger(index.data.epoch) || index.data.epoch < 0) throw new TypeError("invalid_cache_index");
    if (index.data.identity) index.data.identity = cacheIdentity(index.data.identity);
    if (index.data.server) index.data.server = endpoint(index.data.server);
    if (index.data.identity && index.data.identity.server !== index.data.server) throw new TypeError("invalid_cache_connection");
  } catch (failure) { index.data = defaults(); report(failure); }
  const state = () => ({ epoch: index.data.epoch, identity: index.data.identity, error });
  const emit = (kind, client = null, source = null) => onChange({ ...state(), kind, client }, source);
  const file = (identity) => path.join(directory, `${createHash("sha256").update(`${identity.server}\0${identity.account}`).digest("hex")}.json`);
  const clearFiles = () => {
    for (const name of fs.readdirSync(directory)) {
      if (/^[a-f0-9]{64}\.json$/.test(name)) fs.unlinkSync(path.join(directory, name));
    }
    database = null;
  };
  function clear(server = index.data.server) {
    index.data = { ...defaults(), server, epoch: index.data.epoch + 1 };
    database = null;
    try {
      clearFiles();
      index.write();
      if (fs.existsSync(disabled)) fs.unlinkSync(disabled);
      error = null;
    } catch (failure) { report(failure); }
    emit("clear");
  }
  function open(identity) {
    const saved = new LowSync(new JSONFileSync(file(identity)), { schema: SCHEMA, identity, client: null });
    saved.read();
    if (saved.data.schema !== SCHEMA || JSON.stringify(cacheIdentity(saved.data.identity)) !== JSON.stringify(identity)) {
      throw new TypeError("invalid_cache_identity");
    }
    if (saved.data.client) {
      cacheClient(saved.data.client);
      if (cachePrincipal(saved.data.client) !== identity.account || cacheRevision(saved.data.client) !== identity.revision) {
        throw new TypeError("invalid_cache_principal");
      }
    }
    database = saved;
  }
  return {
    get state() { return state(); },
    get server() { return index.data.server; },
    setConnection(server) {
      const selected = server === null ? null : endpoint(server);
      if (selected !== index.data.server) clear(selected);
    },
    confirm(value) {
      const identity = cacheIdentity(value);
      if (identity.server !== index.data.server) throw new Error("缓存不属于当前连接。");
      if (identity.account !== "public" && getSession(identity.server)?.account !== identity.account) throw new Error("缓存不属于当前账户。");
      if (JSON.stringify(identity) === JSON.stringify(index.data.identity) && !error) return;
      index.data.identity = identity;
      index.data.epoch += 1;
      database = null;
      try {
        clearFiles();
        index.write();
        open(identity);
        if (fs.existsSync(disabled)) fs.unlinkSync(disabled);
        error = null;
      } catch (failure) { report(failure); }
      emit("scope");
    },
    restore() {
      const identity = index.data.identity;
      if (!identity) return { ...state(), client: null };
      if (fs.existsSync(disabled)) { error = message; return { ...state(), identity: null, client: null }; }
      if (identity.account !== "public" && getSession(identity.server)?.account !== identity.account) {
        clear();
        return { ...state(), client: null };
      }
      try {
        if (!database) open(identity);
        return { ...state(), client: database.data.client };
      } catch (failure) { report(failure); return { ...state(), client: null }; }
    },
    persist(value, epoch, source = null) {
      const client = cacheClient(value);
      if (!Number.isSafeInteger(epoch) || epoch < 0) throw new TypeError("缓存版本无效。");
      if (epoch !== index.data.epoch) return { accepted: false, reason: "identity_changed" };
      const identity = index.data.identity;
      if (!identity || cachePrincipal(client) !== identity.account || cacheRevision(client) !== identity.revision) throw new Error("缓存内容不属于当前账户或访问范围。");
      try {
        if (!database) open(identity);
        const previous = database.data.client;
        const queries = new Map(previous?.buster === client.buster
          ? previous.clientState.queries.map((query) => [query.queryHash, query]) : []);
        let changed = false;
        for (const query of client.clientState.queries) {
          const prior = queries.get(query.queryHash);
          if (prior && prior.state.dataUpdatedAt > query.state.dataUpdatedAt) continue;
          if (prior && JSON.stringify(prior.state.data) === JSON.stringify(query.state.data)
              && prior.state.dataUpdatedAt === query.state.dataUpdatedAt) continue;
          queries.set(query.queryHash, prior && prior.state.dataUpdatedAt === query.state.dataUpdatedAt
            ? { ...query, state: { ...query.state, dataUpdatedAt: prior.state.dataUpdatedAt + 1 } } : query);
          changed = true;
        }
        if (!changed) return { accepted: true };
        database.data.client = { ...client, clientState: { mutations: [], queries: [...queries.values()] } };
        database.write();
        error = null;
        emit("update", database.data.client, source);
        return { accepted: true };
      } catch (failure) { report(failure); emit("error"); throw new Error(message); }
    },
    clear,
  };
}

module.exports = { createQueryPersistence, cacheClient, cacheIdentity };
