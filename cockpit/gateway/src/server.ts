import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { config } from "./config.js";
import { identityOf, proxy } from "./proxy.js";
import { resolve, tokenFrom } from "../../shared/admission.js";

/**
 * The public gateway for hand-facing traffic.
 *
 * It is the one process allowed to reach the private core machine through
 * the tunnel. Admitting the whole gateway machine into the tailnet would be
 * too coarse-grained, so the tailnet daemon runs in userspace networking
 * inside this process's own container — compromising the host does not
 * grant tailnet access.
 *
 * Routes, all pure forwarding with zero business logic: an MCP endpoint for
 * hand-facing traffic including SSE streaming; a data endpoint for
 * human-facing data consumed by the API layer; a bundle/install endpoint
 * for equipment distribution, retiring an earlier standalone service; and
 * a health endpoint for local liveness checks, exempt from admission.
 *
 * Admission reuses the same shared module and the same lock as the panel
 * service — forking the lock would blur the sanitization boundary.
 */

/**
 * The flag marking this service as having its own separate gatekeeper is
 * always true unless explicitly overridden for local debugging, since the
 * private side's own admission list is itself a lock.
 *
 * Without this, the dev-mode check would fall back to fully open just
 * because no local plaintext token is configured. This service defaults to
 * binding all interfaces and sits in front of full private-side read/write
 * access — the consequence has been observed directly: an anonymous caller
 * with no token could read the full snapshot, list every tool, and
 * successfully write to the source of truth. One missing environment
 * variable turning into anonymous public write access to the source of
 * truth is a default that must never exist. Regression assertions guard
 * this at the end of the smoke test.
 */
const ADMISSION = {
  admissionUrl: config.appUrl,
  accessTokens: [],
  guardedElsewhere: true,
};

/** The upstream path allowlist — only these prefixes may be forwarded,
 preventing the gateway from becoming an arbitrary SSRF pivot. */
function upstreamOf(rawPath: string): { base: string; path: string } | null {
  // takes only the path and query, discarding any scheme or host-shaped
  // input to block an absolute URL from being smuggled through
  if (!rawPath.startsWith("/")) return null;
  if (rawPath.includes("..")) return null;
  const bare = rawPath.split("?", 1)[0]!;
  if (bare === "/mcp" || bare === "/oc" || bare === "/oc.ps1"
      || bare === "/oc-codex.ps1" || bare === "/oc-mcp.ps1" || bare === "/setup"
      || bare === "/setup-redirect.js" || bare.startsWith("/bundle/")
      || bare === "/v1/bootstrap/oc" || bare === "/v1/bootstrap/oc.ps1"
      || bare === "/v1/bootstrap/oc-codex.ps1" || bare === "/v1/bootstrap/oc-mcp.ps1"
      || bare === "/v1/bootstrap/sessions"
      || bare === "/v1/account/device-authorizations"
      || bare === "/v1/account/device-authorizations/exchange"
      || bare === "/v1/account/hands"
      || bare === "/v1/hands/host-links"
      || bare === "/v1/workspaces/observe"
      || bare.startsWith("/v1/distribution/")) return { base: config.appUrl, path: rawPath };
  return null;
}

function deny(res: ServerResponse, code: number, error: string): void {
  res.writeHead(code, { "content-type": "application/json" });
  res.end(JSON.stringify({ error }));
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const path = req.url ?? "/";

  if (path.split("?", 1)[0] === "/health") {
    res.writeHead(200, { "content-type": "text/plain" });
    res.end("ok\n");
    return;
  }

  const upstream = upstreamOf(path);
  if (!upstream) return deny(res, 404, "not found");

  const bare = path.split("?", 1)[0];
  if (bare === "/oc" || bare === "/oc.ps1" || bare === "/oc-codex.ps1"
      || bare === "/oc-mcp.ps1" || bare === "/setup" || bare === "/setup-redirect.js"
      || bare === "/v1/bootstrap/oc" || bare === "/v1/bootstrap/oc.ps1"
      || bare === "/v1/bootstrap/oc-codex.ps1" || bare === "/v1/bootstrap/oc-mcp.ps1"
      || bare === "/v1/account/device-authorizations"
      || bare === "/v1/account/device-authorizations/exchange") {
    await proxy(req, res, upstream.path, { hand: "anonymous", user: "" }, config, upstream.base);
    return;
  }

  const token = tokenFrom(req.headers);
  const identity = await resolve(token, ADMISSION);
  if (identity === null) {
    // never explains why a request was rejected, avoiding an oracle for
    // token probing
    return deny(res, 401, "unauthorized");
  }

  await proxy(
    req, res, upstream.path, identityOf(token, config, identity),
    config, upstream.base,
  );
}

const server = createServer((req, res) => {
  handle(req, res).catch(() => {
    if (!res.headersSent) deny(res, 500, "internal error");
    else res.end();
  });
});

server.listen(config.port, config.host, () => {
  console.log(`oc-cockpit gateway on http://${config.host}:${config.port} → oc-app=${config.appUrl} [Account 准入]`);
});
