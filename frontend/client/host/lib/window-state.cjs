"use strict";

const fs = require("node:fs");
const { APP_ORIGIN } = require("./app-protocol.cjs");

const SCHEMA = "oc.client-windows/1";

function workspaceRoute(value, { connection = false } = {}) {
  if (typeof value !== "string" || value.length > 8192 || /[\u0000-\u001f\u007f\\]/u.test(value)) throw new TypeError("窗口地址无效。");
  const url = new URL(value, APP_ORIGIN);
  if (`${url.protocol}//${url.host}` !== APP_ORIGIN || url.username || url.password
    || !(url.pathname === "/cockpit" || (connection && url.pathname === "/connect"))
    || [...url.searchParams.keys()].some((key) => /token|password|secret|credential|code_verifier/i.test(key))) {
    throw new TypeError("只能打开 OC 本机工作面。");
  }
  return `${url.pathname}${url.search}${url.hash}`;
}

function visibleBounds(value, areas) {
  const primary = areas[0] ?? { x: 0, y: 0, width: 1360, height: 940 };
  const valid = value && ["x", "y", "width", "height"].every((key) => Number.isSafeInteger(value[key]));
  const prior = valid ? value : { x: primary.x + 40, y: primary.y + 40, width: 1360, height: 940 };
  const area = areas.find((area) => Math.min(prior.x + prior.width, area.x + area.width) - Math.max(prior.x, area.x) >= 80
    && Math.min(prior.y + prior.height, area.y + area.height) - Math.max(prior.y, area.y) >= 80) ?? primary;
  const width = Math.min(area.width, Math.max(Math.min(900, area.width), prior.width));
  const height = Math.min(area.height, Math.max(Math.min(640, area.height), prior.height));
  return { x: Math.max(area.x, Math.min(prior.x, area.x + area.width - width)),
    y: Math.max(area.y, Math.min(prior.y, area.y + area.height - height)), width, height };
}

function sameScope(a, b) {
  return a?.server === b?.server && a?.account === b?.account && a?.revision === b?.revision;
}

async function createWindowState({ file, log, warn = console.warn }) {
  const { LowSync } = await import("lowdb");
  const { JSONFileSync } = await import("lowdb/node");
  const defaults = () => ({ schema: SCHEMA, identity: null, windows: [] });
  const database = new LowSync(new JSONFileSync(file), defaults());
  const failure = (error) => {
    log("error", { event: "window-state-error", error: error.name });
    warn("OC window restoration storage unavailable");
  };
  try {
    if (fs.existsSync(file) && fs.statSync(file).size > 2 * 1024 * 1024) throw new TypeError("Invalid window snapshot");
    database.read();
    if (database.data.schema !== SCHEMA || !Array.isArray(database.data.windows)) throw new TypeError("Invalid window snapshot");
    for (const record of database.data.windows) {
      if (!record || typeof record.id !== "string" || typeof record.maximized !== "boolean") throw new TypeError("Invalid window record");
      workspaceRoute(record.route, { connection: true });
    }
  } catch (error) { failure(error); database.data = defaults(); }

  return {
    restore(identity, areas) {
      const authorized = identity !== null && sameScope(identity, database.data.identity);
      return database.data.windows.map((record) => ({
        id: record.id, maximized: record.maximized,
        bounds: visibleBounds(record.bounds, areas),
        route: authorized ? workspaceRoute(record.route, { connection: true }) : null,
      }));
    },
    save(records, identity) {
      const windows = records.map((record) => ({
        id: record.id, route: identity ? workspaceRoute(record.route, { connection: true }) : "/cockpit",
        bounds: { ...record.bounds }, maximized: record.maximized,
      }));
      database.data = { schema: SCHEMA, identity, windows };
      try { database.write(); } catch (error) { failure(error); }
    },
    clearRoutes() {
      database.data = { ...database.data, identity: null,
        windows: database.data.windows.map((record) => ({ ...record, route: "/cockpit" })) };
      try { database.write(); } catch (error) { failure(error); }
    },
  };
}

module.exports = { createWindowState, visibleBounds, workspaceRoute };
