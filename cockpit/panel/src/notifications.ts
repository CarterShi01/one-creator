/** Authenticated JSON relay for account-scoped Web Push settings. */

import type { IncomingMessage, ServerResponse } from "node:http";
import type { Principal } from "./principal.js";
import type { TunnelOptions } from "./tunnel.js";

const MAX_BODY = 16 * 1024;
const ID = /^\/api\/notifications\/subscriptions\/(nsub_[a-f0-9]{32})$/;

export function isNotificationRoute(path: string): boolean {
  return path === "/api/notifications" || path.startsWith("/api/notifications/");
}

function json(res: ServerResponse, status: number, value: unknown): void {
  res.writeHead(status, { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff" });
  res.end(JSON.stringify(value));
}

async function body(req: IncomingMessage): Promise<Buffer> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    const selected = Buffer.from(chunk as Uint8Array);
    size += selected.length;
    if (size > MAX_BODY) throw new RangeError("body_too_large");
    chunks.push(selected);
  }
  return Buffer.concat(chunks);
}

function target(method: string, path: string): string | null {
  if (method === "GET" && path === "/api/notifications/capabilities") return "/v1/notifications/capabilities";
  if (["GET", "POST"].includes(method) && path === "/api/notifications/subscriptions") return "/v1/notifications/subscriptions";
  if (method === "POST" && path === "/api/notifications/test") return "/v1/notifications/test";
  const match = ID.exec(path);
  if (match && ["PATCH", "DELETE"].includes(method)) return `/v1/notifications/subscriptions/${match[1]}`;
  return null;
}

export async function relayNotifications(req: IncomingMessage, res: ServerResponse, url: URL, principal: Principal, options: TunnelOptions): Promise<boolean> {
  if (!isNotificationRoute(url.pathname)) return false;
  const method = String(req.method ?? "GET").toUpperCase();
  const upstreamPath = target(method, url.pathname);
  if (!upstreamPath) { json(res, 404, { error: "not_found" }); return true; }
  if (!options.appUrl || !principal.credential) { json(res, 503, { error: "notifications_unavailable", detail: "OC App 未配置" }); return true; }
  let payload: Buffer | undefined;
  try { if (["POST", "PATCH"].includes(method)) payload = await body(req); }
  catch { json(res, 413, { error: "body_too_large" }); return true; }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), Math.max(options.timeoutMs, 30_000));
  res.once("close", () => controller.abort());
  try {
    const upstream = await fetch(`${options.appUrl}${upstreamPath}`, {
      method, signal: controller.signal,
      headers: { accept: "application/json", authorization: `Bearer ${principal.credential}`, ...(payload ? { "content-type": "application/json" } : {}) },
      ...(payload ? { body: payload } : {}),
    });
    const responseBody = Buffer.from(await upstream.arrayBuffer());
    res.writeHead(upstream.status, { "content-type": upstream.headers.get("content-type") ?? "application/json; charset=utf-8", "content-length": String(responseBody.length), "cache-control": "no-store", "x-content-type-options": "nosniff" });
    res.end(responseBody);
  } catch (error) {
    json(res, 503, { error: "notifications_unavailable", detail: (error as Error)?.name === "AbortError" ? "timeout" : "connect failed" });
  } finally { clearTimeout(timer); }
  return true;
}
