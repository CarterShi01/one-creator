"use strict";

const { randomUUID } = require("node:crypto");

const RESOURCES = new Set(["message", "agent", "work", "project", "space", "team", "account", "information", "resident", "automation", "system"]);

function object(value, keys) {
  return value && typeof value === "object" && !Array.isArray(value)
    && Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key));
}

function changeEvent(value) {
  return object(value, ["resource", "id", "sequence"]) && RESOURCES.has(value.resource)
    && typeof value.id === "string" && value.id.length > 0 && value.id.length <= 4096
    && value.id.isWellFormed() && !/[\u0000-\u001f\u007f-\u009f]/u.test(value.id)
    && Number.isSafeInteger(value.sequence) && value.sequence > 0;
}

async function createResourceStream({
  getConnection, fetch, onNotice, log = () => {}, onUnauthorized = async () => {},
  EventSource: Source, setTimeout: later = setTimeout, clearTimeout: cancel = clearTimeout,
  random = Math.random,
}) {
  const EventSource = Source ?? (await import("eventsource")).EventSource;
  let connection = null;
  let source = null;
  let timer = null;
  let disposed = false;
  let revision = 0;
  let attempt = 0;
  let lastSequence = 0;
  let ready = false;
  let notice = { type: "state", state: "idle", epoch: 0 };

  function state(value) {
    notice = { type: "state", state: value, epoch: connection?.epoch ?? notice.epoch };
    onNotice(notice);
    log("push", { event: "connection", state: value });
  }

  function close() {
    if (timer !== null) cancel(timer);
    timer = null;
    source?.close();
    source = null;
    ready = false;
  }

  function retry(captured, failed) {
    if (captured !== connection || failed !== source || disposed) return;
    close();
    state("degraded");
    const delay = Math.min(30_000, 1_000 * (2 ** Math.min(attempt++, 5))) * (.8 + random() * .4);
    timer = later(() => { timer = null; void sync(true); }, delay);
  }

  function open(captured) {
    if (disposed || captured !== connection) return;
    state("connecting");
    lastSequence = 0;
    const active = new EventSource(`${captured.origin}/v1/changes`, {
      fetch: async (input, init) => {
        const url = new URL(typeof input === "string" || input instanceof URL ? input : input.url);
        if (url.origin !== captured.origin || url.pathname !== "/v1/changes" || url.search || url.username || url.password) {
          throw new Error("Untrusted resource stream URL");
        }
        if (captured !== connection || disposed) throw new Error("Resource stream context changed");
        const headers = new Headers(init?.headers);
        headers.set("accept", "text/event-stream");
        headers.set("authorization", `Bearer ${captured.token}`);
        headers.set("x-request-id", randomUUID());
        return fetch(url.href, { ...init, headers, credentials: "omit", redirect: "manual" });
      },
    });
    source = active;

    function parse(event) {
      if (captured !== connection || source !== active || disposed) return null;
      if (typeof event.data !== "string" || event.data.length > 8192
        || (captured.token.length >= 16 && event.data.includes(captured.token))) {
        throw new Error("Invalid resource stream envelope");
      }
      return JSON.parse(event.data);
    }

    function listen(name, callback) {
      active.addEventListener(name, (event) => {
        if (captured !== connection || source !== active || disposed) return;
        try { callback(parse(event), event); }
        catch {
          log("error", { event: "push-invalid" });
          retry(captured, active);
        }
      });
    }

    listen("ready", (value) => {
      if (ready || !object(value, ["sequence"]) || value.sequence !== 0) throw new Error("Invalid ready");
      ready = true;
      attempt = 0;
      state("live");
      onNotice({ type: "reset", epoch: captured.epoch });
    });
    listen("change", (value, event) => {
      if (!ready || !changeEvent(value) || value.sequence !== lastSequence + 1
        || event.lastEventId !== String(value.sequence)) throw new Error("Invalid sequence");
      lastSequence = value.sequence;
      log("push", { event: "resource-changed", resource: value.resource });
      onNotice({ type: "change", change: { resource: value.resource, id: value.id, sequence: value.sequence }, epoch: captured.epoch });
    });
    listen("reset", (value) => {
      if (!object(value, ["reason"]) || !["overflow", "source_unavailable", "authorization_changed"].includes(value.reason)) throw new Error("Invalid reset");
      if (value.reason === "authorization_changed") {
        onNotice({ type: "identity", epoch: captured.epoch });
        Promise.resolve(onUnauthorized(captured.origin, captured.token)).catch(() => {
          log("error", { event: "push-auth-check-failed" });
        });
      }
      retry(captured, active);
    });
    active.addEventListener("error", (event) => {
      if (captured !== connection || source !== active || disposed) return;
      retry(captured, active);
      if (event.code === 401) {
        Promise.resolve(onUnauthorized(captured.origin, captured.token)).catch(() => {
          log("error", { event: "push-auth-check-failed" });
        });
      }
    });
  }

  async function sync(force = false) {
    if (disposed) return;
    const current = ++revision;
    let next;
    try { next = await getConnection(); }
    catch {
      if (current === revision && !disposed) {
        log("error", { event: "push-connect-failed" });
        close();
        connection = null;
        state("degraded");
        timer = later(() => { timer = null; void sync(); }, 1000);
      }
      return;
    }
    if (current !== revision || disposed) return;
    if (!force && next && connection && next.origin === connection.origin
      && next.token === connection.token && next.epoch === connection.epoch) return;
    close();
    connection = next?.token ? { origin: next.origin, token: next.token, epoch: next.epoch } : null;
    attempt = force ? attempt : 0;
    if (connection) open(connection);
    else state("idle");
  }

  return {
    sync,
    get state() { return { ...notice }; },
    close() { disposed = true; revision++; close(); connection = null; state("idle"); },
  };
}

module.exports = { createResourceStream, changeEvent };
