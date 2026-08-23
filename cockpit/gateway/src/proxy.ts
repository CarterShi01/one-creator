import { createHash } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { GatewayConfig } from "./config.js";

/**
 * The reverse-proxy core: forwards a request unchanged to the private side
 * at the other end of the tunnel.
 *
 * Zero business logic is a hard constraint on this module: no payload
 * parsing, no projection, nothing written to disk, no body caching. A
 * persistent copy of private-side data should never exist on the public
 * machine — this is exactly where the tunnel approach is safer than a bus:
 * a compromise only yields whatever happened to be passing through at that
 * moment, and every request leaves an audit trail on the private side.
 *
 * Only two things are added: a header marking the request as coming from
 * the public face, so private-side auditing can distinguish it from a local
 * call; and a header carrying the calling hand's own identity rather than
 * the gateway's — so the private side decides using its existing identity
 * logic with no loss of functional parity, and an audit trail can be traced
 * to the specific hand.
 */

/** Hop-by-hop headers must never be forwarded — doing so would break
 connection semantics. */
const HOP_BY_HOP = new Set([
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
  "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length",
]);

/** Client-supplied credentials are stripped from generic forwarding. The
 *  admitted Bearer credential is added back only for Contexture's `/mcp`
 *  endpoint, where the OC App verifies the same principal independently;
 *  it must never reach Distribution. Every `x-oc-*` header is stripped and
 *  re-injected — these
 *  four headers are the gateway's own assertion, and a caller must never be
 *  able to forge them.
 *
 *  The principal header is the costliest one to get wrong: miss stripping
 *  it, and anyone could add a header claiming someone else's identity and
 *  read or write the private side as them. A regression assertion guards
 *  this at the end of the smoke test — never skip it before deploying. */
const STRIP = new Set([
  "authorization", "cookie",
  "x-oc-face", "x-oc-hand", "x-oc-public-base", "x-oc-principal",
]);

/** The caller identity resolved by the gateway. An empty user means a
 legacy key or deployment-level token — passing admission but unattributed. */
export interface GatewayIdentity {
  hand: string;
  user: string;
}

/**
 * Resolves a token to an identity.
 *
 * Different from an earlier version that returned a bare string: the source
 * of truth for identity moved from the public machine's own environment
 * config to the private side's admission list. The old approach let the
 * public machine decide "what name does this token have," and the public
 * machine is an exposed surface — it should never be the authority for
 * anyone's identity. It now only relays what the private side says.
 *
 * The local env config still serves as a fallback display name when the
 * private side gives no label, but it no longer produces a user.
 */
export function identityOf(
  token: string | null,
  cfg: GatewayConfig,
  resolved?: { user: string; engine: string } | null,
): GatewayIdentity {
  if (!token) return { hand: "anonymous", user: "" };
  const user = resolved?.user ?? "";
  const mapped = cfg.handMap.get(token);
  const hand = mapped
    ?? (user ? `${user}-hand` : "hand-" + createHash("sha256").update(token, "utf8").digest("hex").slice(0, 8));
  return { hand, user };
}

function outboundHeaders(
  req: IncomingMessage,
  identity: GatewayIdentity,
  publicBase: string,
  forwardBearer: boolean,
): Headers {
  const h = new Headers();
  for (const [k, v] of Object.entries(req.headers)) {
    const key = k.toLowerCase();
    if (HOP_BY_HOP.has(key) || STRIP.has(key) || v === undefined) continue;
    h.set(key, Array.isArray(v) ? v.join(", ") : String(v));
  }
  h.set("x-oc-face", "public");
  h.set("x-oc-hand", identity.hand);
  // sent only when an identity genuinely exists — sending an empty
  // principal header and not sending it at all are different: the private
  // side's shape check treats an empty string as anonymous either way, but
  // an audit line reading "claimed an empty identity" reads very
  // differently from "claimed nothing," and audit trails exist to be
  // reconciled against
  if (identity.user) h.set("x-oc-principal", identity.user);
  // tells the private side its own public-facing name, used to stamp an
  // install script reachable from the public side. The value comes from the
  // gateway's own configuration, never from the request — unforgeable
  if (publicBase) h.set("x-oc-public-base", publicBase);
  // Gateway admission and Contexture authentication are separate boundaries.
  // Forward only the admitted Bearer scheme on the sole business endpoint;
  // cookies and every other credential shape stay outside the private side.
  const authorization = req.headers.authorization;
  if (
    forwardBearer
    && typeof authorization === "string"
    && /^Bearer\s+\S+$/i.test(authorization)
  ) {
    h.set("authorization", authorization);
  }
  return h;
}

async function readBody(req: IncomingMessage): Promise<Buffer | undefined> {
  if (req.method === "GET" || req.method === "HEAD") return undefined;
  const chunks: Buffer[] = [];
  for await (const c of req) chunks.push(c as Buffer);
  return Buffer.concat(chunks);
}

/**
 * Forwards a request upstream and streams the response back.
 *
 * SSE: the streamable-HTTP transport pushes an event stream, so the
 * response body is read chunk by chunk and written back incrementally
 * rather than awaited as a whole — awaiting the full text would block until
 * the stream ends, killing any long-lived connection outright. This is the
 * one genuinely difficult part of this module.
 */
export async function proxy(
  req: IncomingMessage,
  res: ServerResponse,
  upstreamPath: string,
  identity: GatewayIdentity,
  cfg: GatewayConfig,
  upstreamBase: string = cfg.appUrl,
): Promise<void> {
  const url = upstreamBase + upstreamPath;
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), cfg.timeoutMs);
  // a client disconnect cancels the upstream request too, rather than
  // leaking a connection to the private side
  res.on("close", () => ac.abort());

  let upstream: Response;
  try {
    const body = await readBody(req);
    const barePath = upstreamPath.split("?", 1)[0];
    const forwardBearer = upstreamBase === cfg.appUrl && barePath === "/mcp";
    upstream = await fetch(url, {
      method: req.method ?? "GET",
      headers: outboundHeaders(req, identity, cfg.publicBase, forwardBearer),
      body,
      signal: ac.signal,
    });
  } catch (e) {
    clearTimeout(timer);
    // an unreachable private side is an accepted, explicit outcome —
    // answered with a clear 503, never a 500, and never leaking the
    // upstream address or a stack trace to a public caller
    if (!res.headersSent) {
      res.writeHead(503, { "content-type": "application/json" });
      res.end(JSON.stringify({
        error: "upstream unavailable",
        detail: (e as Error)?.name === "AbortError" ? "timeout" : "connect failed",
      }));
    }
    return;
  }
  clearTimeout(timer);

  const outHeaders: Record<string, string> = {};
  upstream.headers.forEach((v, k) => {
    if (!HOP_BY_HOP.has(k.toLowerCase())) outHeaders[k] = v;
  });
  res.writeHead(upstream.status, outHeaders);

  if (!upstream.body) {
    res.end();
    return;
  }
  const reader = upstream.body.getReader();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!res.write(Buffer.from(value))) {
        await new Promise((r) => res.once("drain", r));   // backpressure: avoid unbounded memory growth
      }
    }
  } catch {
    // the stream broke, either the client left or upstream dropped — stop
    // writing headers and just close out
  } finally {
    res.end();
  }
}
