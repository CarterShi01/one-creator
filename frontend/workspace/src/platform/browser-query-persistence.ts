import { createStore, del, get, update } from "idb-keyval";
import type { PersistedClient } from "@tanstack/query-persist-client-core";
import {
  isPersistedClient, mergePersistedQueries, persistedIdentity, sameCacheIdentity,
  type QueryCacheBootstrap, type QueryCacheEvent, type QueryPersistenceBridge,
} from "./query-persistence";

const VERSION = "oc.browser-query-cache/1";
const INDEX = "current";
const problem = "离线缓存暂不可用，联网内容仍可使用。请检查浏览器的存储权限和剩余空间。";
interface StoredCache { readonly version: string; readonly hint: string | null; readonly state: QueryCacheBootstrap; }

export function createBrowserQueryPersistence(target: Window): QueryPersistenceBridge {
  const store = createStore("oc-query-cache", "queries");
  const hint = () => {
    const name = target.location.protocol === "https:" ? "__Host-oc_cache_scope" : "oc_cache_scope";
    const tag = target.document.cookie.split(";").map((part) => part.trim())
      .find((part) => part.startsWith(`${name}=`))?.slice(name.length + 1) ?? null;
    return tag && /^[a-f0-9]{64}$/.test(tag) ? tag : null;
  };
  let current: QueryCacheBootstrap = { epoch: 0, identity: null, client: null, error: null };
  let tail = Promise.resolve();
  let loaded = false;
  let generation = 0;
  let boundHint: string | null = null;
  const listeners = new Set<(event: QueryCacheEvent) => void>();
  const Channel = (target as Window & { BroadcastChannel?: typeof BroadcastChannel }).BroadcastChannel;
  let channel: BroadcastChannel | null = null;
  const emit = (kind: QueryCacheEvent["kind"], broadcast = true, local = true) => {
    const event = { ...current, kind, local };
    for (const listener of listeners) listener(event);
    if (broadcast) channel?.postMessage({ ...event, local: false });
  };
  const queue = <T>(action: () => Promise<T>): Promise<T> => {
    const result = tail.then(action);
    tail = result.then(() => undefined, () => undefined);
    return result;
  };
  async function load() {
    if (loaded) return;
    const value = await get<StoredCache>(INDEX, store);
    if (value?.version === VERSION && value.state && Number.isSafeInteger(value.state.epoch)
        && value.state.identity?.server === target.location.origin
        && typeof value.state.identity.account === "string" && typeof value.state.identity.revision === "string"
        && (value.state.identity.account === "public" || (value.hint !== null && value.hint === hint()))
        && (!value.state.client || (isPersistedClient(value.state.client)
          && sameCacheIdentity(persistedIdentity(value.state.client, target.location.origin), value.state.identity)))) {
      current = value.state; boundHint = value.hint;
    }
    else if (value) await del(INDEX, store);
    loaded = true;
  }
  async function save(): Promise<boolean> {
    const candidate = current;
    const client = candidate.client;
    const expectedHint = boundHint;
    if (!client) return false;
    let accepted = false;
    let merged = candidate;
    await update<StoredCache>(INDEX, (previous) => {
      if (expectedHint !== hint() || (previous?.version === VERSION && previous.state.epoch > candidate.epoch)) {
        return previous ?? { version: VERSION, hint: null, state: { epoch: candidate.epoch + 1, identity: null, client: null, error: null } };
      }
      const prior = previous?.version === VERSION && previous.hint === expectedHint
        && sameCacheIdentity(previous.state.identity, candidate.identity) ? previous.state.client : null;
      merged = { ...candidate, client: mergePersistedQueries(prior, client) };
      accepted = true;
      return { version: VERSION, hint: expectedHint, state: merged };
    }, store);
    if (accepted) current = merged;
    return accepted;
  }
  const failure = () => { current = { ...current, error: problem }; emit("error", false); };
  return {
    identityHint: hint,
    restore: () => queue(async () => {
      try { await load(); return current; }
      catch { failure(); return current; }
    }),
    persist: (client: PersistedClient, epoch: number) => {
      const expected = generation;
      return queue(async () => {
        await load();
        if (generation !== expected || epoch !== current.epoch) return false;
        const identity = persistedIdentity(client, target.location.origin);
        if (!identity) return false;
        if (current.identity && boundHint !== hint()) {
          const previousHint = boundHint;
          generation += 1;
          current = { epoch: current.epoch + 1, identity: null, client: null, error: null };
          boundHint = null;
          await update<StoredCache>(INDEX, (previous) => previous && previous.hint !== previousHint
            ? previous : { version: VERSION, hint: null, state: current }, store);
          emit("clear", false);
          return false;
        }
        if (identity.account !== "public" && !hint()) {
          current = { ...current, error: "当前连接尚未确认离线身份，暂不保存本机缓存。" };
          emit("error", false);
          return false;
        }
        if (current.identity && !sameCacheIdentity(current.identity, identity)) {
          current = { epoch: current.epoch + 1, identity, client: null, error: null };
          emit("scope");
        }
        current = { ...current, identity, client: mergePersistedQueries(current.client, client), error: null };
        boundHint = hint();
        try { const accepted = await save(); if (accepted) emit("update"); return accepted; }
        catch (error) { failure(); throw error; }
      });
    },
    clear: () => {
      const previousHint = boundHint;
      const foreign = current.identity !== null && previousHint !== hint();
      generation += 1;
      boundHint = null;
      current = { epoch: current.epoch + 1, identity: null, client: null, error: null };
      emit("clear", !foreign);
      return queue(async () => {
        const before = current.epoch;
        await update<StoredCache>(INDEX, (previous) => {
          if (foreign && previous && previous.hint !== previousHint) return previous;
          current = { ...current, epoch: Math.max(current.epoch, (previous?.state.epoch ?? -1) + 1), identity: null, client: null };
          return { version: VERSION, hint: null, state: current };
        }, store);
        loaded = true;
        if (before !== current.epoch) emit("clear", !foreign);
      });
    },
    observe: (listener) => {
      listeners.add(listener);
      if (!channel && Channel) {
        channel = new Channel("oc-query-cache");
        channel.onmessage = (message: MessageEvent<QueryCacheEvent>) => {
          const event = message.data;
          if (!event || !["scope", "clear", "update", "error"].includes(event.kind)) return;
          if (event.kind === "clear") {
            generation += 1;
            boundHint = null;
            current = { epoch: Math.max(current.epoch + 1, event.epoch), identity: null, client: null, error: null };
            emit("clear", false, false);
          } else if (sameCacheIdentity(current.identity, event.identity) && isPersistedClient(event.client)) {
            current = { ...current, client: mergePersistedQueries(current.client, event.client) };
            emit("update", false, false);
          }
        };
      }
      return () => {
        listeners.delete(listener);
        if (!listeners.size) { channel?.close(); channel = null; }
      };
    },
  };
}
