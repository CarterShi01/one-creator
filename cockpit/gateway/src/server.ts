import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { config } from "./config.js";
import { identityOf, proxy } from "./proxy.js";
import { publicPathOf } from "./surface.js";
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

function deny(
  res: ServerResponse, code: number, error: string,
  headers: Record<string, string> = {},
): void {
  res.writeHead(code, { "content-type": "application/json", ...headers });
  res.end(JSON.stringify({ error }));
}

/** Marks a 404 the gateway produced itself, so a Client never mistakes "not
 forwarded" for the App's "not found" (e.g. an already revoked credential). */
const NOT_FORWARDED = { "x-oc-gateway": "not-forwarded" };

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const path = req.url ?? "/";

  if (path.split("?", 1)[0] === "/health") {
    res.writeHead(200, { "content-type": "text/plain" });
    res.end("ok\n");
    return;
  }

  const entry = publicPathOf(path);
  if (!entry) return deny(res, 404, "not found", NOT_FORWARDED);

  if (entry.auth === "anonymous") {
    await proxy(
      req, res, path, { hand: "anonymous", user: "" }, config, config.appUrl,
      { preserveCookie: path.split("?", 1)[0] === "/oauth/authorize" },
    );
    return;
  }

  const token = tokenFrom(req.headers);
  const identity = await resolve(token, ADMISSION);
  if (identity === null) {
    if (path.split("?", 1)[0] === "/mcp") {
      // The OC App remains the authoritative verifier. Let its MCP middleware
      // return the RFC 9728 resource_metadata challenge needed for OAuth
      // discovery; no unauthenticated request reaches a business capability.
      await proxy(req, res, path, { hand: "anonymous", user: "" }, config, config.appUrl);
      return;
    }
    // never explains why a request was rejected, avoiding an oracle for
    // token probing
    return deny(res, 401, "unauthorized");
  }

  await proxy(
    req, res, path, identityOf(token, config, identity),
    config, config.appUrl,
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
