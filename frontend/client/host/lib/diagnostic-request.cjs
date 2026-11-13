"use strict";

const { randomUUID } = require("node:crypto");
const { apiRequest } = require("./api-proxy.cjs");

function createDiagnosticRequest({ request, log }) {
  return async (value) => {
    const validated = apiRequest(value);
    const requestId = validated.headers["x-request-id"] ?? randomUUID();
    validated.headers["x-request-id"] = requestId;
    const started = Date.now();
    const content = { method: validated.method, path: validated.path, requestId };
    try {
      const result = await request(validated);
      log("request", { event: result.status >= 200 && result.status < 300 ? "request" : "request-failed", ...content, status: result.status, durationMs: Date.now() - started });
      return result;
    } catch (error) {
      log("request", { event: "request-failed", ...content, status: 0, durationMs: Date.now() - started });
      throw error;
    }
  };
}

function createDiagnosticFetch({ fetch, log }) {
  return async (url, init = {}) => {
    const headers = new Headers(init.headers);
    const requestId = randomUUID();
    headers.set("x-request-id", requestId);
    const content = { method: (init.method ?? "GET").toUpperCase(), path: new URL(url).pathname, requestId };
    const started = Date.now();
    try {
      const response = await fetch(url, { ...init, headers, credentials: "omit" });
      log("request", { event: response.ok ? "request" : "request-failed", ...content, status: response.status, durationMs: Date.now() - started });
      return response;
    } catch (error) {
      log("request", { event: "request-failed", ...content, status: 0, durationMs: Date.now() - started });
      throw error;
    }
  };
}

module.exports = { createDiagnosticRequest, createDiagnosticFetch };
