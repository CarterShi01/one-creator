/** Thin authenticated relay from Cockpit to OC App's Resident Assistant facade. */

import type { IncomingMessage, ServerResponse } from "node:http";
import { once } from "node:events";
import type { Principal } from "./principal.js";
import type { TunnelOptions } from "./tunnel.js";

const ID = "[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}";
const MAX_BODY = 64 * 1024;

export function isAssistantRoute(path: string): boolean {
  return path === "/api/assistant" || path.startsWith("/api/assistant/");
}

export function isNotebookAssistantRoute(path: string): boolean {
  return path === "/api/notebook-assistant" || path.startsWith("/api/notebook-assistant/");
}

function json(res: ServerResponse, status: number, body: unknown): void {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  res.end(payload);
}

async function body(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > MAX_BODY) throw new RangeError("body_too_large");
    chunks.push(chunk as Buffer);
  }
  const value = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
  if (value == null || typeof value !== "object" || Array.isArray(value)) {
    throw new TypeError("invalid_body");
  }
  return value as Record<string, unknown>;
}

function targetOf(method: string, path: string, search: string, namespace: string): string | null {
  const publicPrefix = `/api/${namespace}`;
  const upstreamPrefix = `/v1/${namespace}`;
  const sessionPattern = new RegExp(`^${publicPrefix}/sessions(?:/(${ID}))?$`);
  const runPattern = new RegExp(`^${publicPrefix}/runs/(${ID})(?:/(events|stop|approval|clarification|messages))?$`);
  if (method === "GET" && path === `${publicPrefix}/capabilities`) {
    return `${upstreamPrefix}/capabilities`;
  }
  if (namespace === "assistant" && method === "GET" && path === "/api/assistant/components") {
    return "/v1/operations/resident-status?resident_id=resident-hermes";
  }
  const session = sessionPattern.exec(path);
  if (method === "GET" && session) {
    return `${upstreamPrefix}/sessions${session[1] ? `/${session[1]}` : ""}`;
  }
  if (method === "POST" && path === `${publicPrefix}/turns`) {
    return `${upstreamPrefix}/turns`;
  }
  const run = runPattern.exec(path);
  if (run && method === "GET" && (run[2] == null || run[2] === "events")) {
    return `${upstreamPrefix}/runs/${run[1]}${run[2] ? `/${run[2]}` : ""}${search}`;
  }
  if (run && method === "POST" && ["stop", "approval", "clarification", "messages"].includes(run[2] ?? "")) {
    return `${upstreamPrefix}/runs/${run[1]}/${run[2]}`;
  }
  return null;
}

function errorBody(value: string): unknown {
  try {
    return JSON.parse(value);
  } catch {
    return { error: "assistant_upstream_rejected", detail: value.slice(0, 500) };
  }
}

export async function relayAssistant(
  req: IncomingMessage,
  res: ServerResponse,
  url: URL,
  principal: Principal,
  options: TunnelOptions,
): Promise<boolean> {
  const namespace = isAssistantRoute(url.pathname)
    ? "assistant"
    : isNotebookAssistantRoute(url.pathname) ? "notebook-assistant" : "";
  if (!namespace) return false;
  const method = String(req.method ?? "GET").toUpperCase();
  const target = targetOf(method, url.pathname, url.search, namespace);
  if (target == null) {
    json(res, 404, { error: "not_found" });
    return true;
  }
  if (!options.appUrl || !principal.credential) {
    json(res, 503, { error: "assistant_unavailable", detail: "OC App 未配置" });
    return true;
  }

  let payload: Record<string, unknown> | undefined;
  try {
    if (method === "POST") payload = await body(req);
  } catch (error) {
    json(res, error instanceof RangeError ? 413 : 400, {
      error: error instanceof RangeError ? "body_too_large" : "invalid_body",
    });
    return true;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs);
  res.once("close", () => controller.abort());
  let upstream: Response;
  try {
    upstream = await fetch(`${options.appUrl}${target}`, {
      method,
      signal: controller.signal,
      headers: {
        accept: target.endsWith("/events") || target.includes("/events?")
          ? "text/event-stream" : "application/json",
        authorization: `Bearer ${principal.credential}`,
        ...(payload ? { "content-type": "application/json" } : {}),
      },
      ...(payload ? { body: JSON.stringify(payload) } : {}),
    });
  } catch (error) {
    clearTimeout(timer);
    json(res, 503, {
      error: "assistant_unavailable",
      detail: (error as Error)?.name === "AbortError" ? "timeout" : "connect failed",
    });
    return true;
  }
  clearTimeout(timer);

  if (!upstream.ok) {
    const text = await upstream.text().catch(() => "");
    json(res, upstream.status, errorBody(text));
    return true;
  }

  const contentType = upstream.headers.get("content-type") ?? "application/json";
  if (!contentType.startsWith("text/event-stream")) {
    const text = await upstream.text();
    res.writeHead(upstream.status, {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
    });
    res.end(text);
    return true;
  }

  res.writeHead(200, {
    "content-type": "text/event-stream; charset=utf-8",
    "cache-control": "no-store",
    "x-accel-buffering": "no",
    "x-content-type-options": "nosniff",
  });
  if (upstream.body == null) {
    res.end();
    return true;
  }
  try {
    for await (const chunk of upstream.body) {
      if (!res.write(Buffer.from(chunk))) await once(res, "drain");
    }
  } catch (error) {
    if (!controller.signal.aborted) throw error;
  } finally {
    if (!res.writableEnded) res.end();
  }
  return true;
}
