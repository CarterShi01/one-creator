/** Authenticated, bounded binary relay for OC App speech endpoints. */

import type { IncomingMessage, ServerResponse } from "node:http";
import type { Principal } from "./principal.js";
import type { TunnelOptions } from "./tunnel.js";

const MAX_AUDIO = 10 * 1024 * 1024;
const MAX_JSON = 16 * 1024;

export function isSpeechRoute(path: string): boolean {
  return path === "/api/speech" || path.startsWith("/api/speech/");
}

function json(res: ServerResponse, status: number, value: unknown): void {
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  res.end(JSON.stringify(value));
}

async function body(req: IncomingMessage, limit: number): Promise<Buffer> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    const selected = Buffer.from(chunk as Uint8Array);
    size += selected.length;
    if (size > limit) throw new RangeError("body_too_large");
    chunks.push(selected);
  }
  return Buffer.concat(chunks);
}

function target(method: string, url: URL): string | null {
  if (method === "GET" && url.pathname === "/api/speech/capabilities") {
    return "/v1/speech/capabilities";
  }
  if (method === "POST" && url.pathname === "/api/speech/transcriptions") {
    const language = url.searchParams.get("language") ?? "auto";
    if (!["auto", "zh", "en"].includes(language)) return null;
    return `/v1/speech/transcriptions?language=${encodeURIComponent(language)}`;
  }
  if (method === "POST" && url.pathname === "/api/speech/synthesis") {
    return "/v1/speech/synthesis";
  }
  return null;
}

export async function relaySpeech(
  req: IncomingMessage,
  res: ServerResponse,
  url: URL,
  principal: Principal,
  options: TunnelOptions,
): Promise<boolean> {
  if (!isSpeechRoute(url.pathname)) return false;
  const method = String(req.method ?? "GET").toUpperCase();
  const upstreamPath = target(method, url);
  if (!upstreamPath) {
    json(res, 404, { error: "not_found" });
    return true;
  }
  if (!options.appUrl || !principal.credential) {
    json(res, 503, { error: "speech_unavailable", detail: "OC App 未配置" });
    return true;
  }

  let payload: Buffer | undefined;
  try {
    if (method === "POST") {
      payload = await body(req, url.pathname.endsWith("/transcriptions") ? MAX_AUDIO : MAX_JSON);
    }
  } catch {
    json(res, 413, { error: "body_too_large" });
    return true;
  }

  const contentType = url.pathname.endsWith("/transcriptions")
    ? String(req.headers["content-type"] ?? "application/octet-stream")
    : "application/json";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), Math.max(options.timeoutMs, 60_000));
  res.once("close", () => controller.abort());
  let upstream: Response;
  try {
    upstream = await fetch(`${options.appUrl}${upstreamPath}`, {
      method,
      signal: controller.signal,
      headers: {
        accept: url.pathname.endsWith("/synthesis") ? "audio/aac" : "application/json",
        authorization: `Bearer ${principal.credential}`,
        ...(payload ? { "content-type": contentType } : {}),
      },
      ...(payload ? { body: payload } : {}),
    });
  } catch (error) {
    clearTimeout(timer);
    json(res, 503, {
      error: "speech_unavailable",
      detail: (error as Error)?.name === "AbortError" ? "timeout" : "connect failed",
    });
    return true;
  }
  clearTimeout(timer);
  const responseType = upstream.headers.get("content-type") ?? "application/json";
  const responseBody = Buffer.from(await upstream.arrayBuffer());
  res.writeHead(upstream.status, {
    "content-type": responseType,
    "content-length": String(responseBody.length),
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  res.end(responseBody);
  return true;
}
