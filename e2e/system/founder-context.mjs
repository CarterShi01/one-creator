// Online E2E is intentionally performed as the Founder who will review the
// result.  This helper consumes the already-bound browser session only long
// enough to validate its public principal projection.  It never writes or
// prints the session value.
const origin = process.env.OC_E2E_COCKPIT_ORIGIN;
const session = process.env.OC_E2E_SESSION_TOKEN;
const expectedId = process.env.OC_E2E_FOUNDER_ID?.trim();

if (!origin || !session) {
  throw new Error("the Founder acceptance session is not bound");
}

let url;
try { url = new URL("/api/me", origin); }
catch { throw new Error("the bound acceptance environment has an invalid origin"); }
if (url.protocol !== "https:" && url.hostname !== "127.0.0.1" && url.hostname !== "localhost") {
  throw new Error("a Founder acceptance session may only be used with HTTPS");
}

const response = await fetch(url, {
  headers: { cookie: `oc_session=${session}`, accept: "application/json" },
  signal: AbortSignal.timeout(15_000),
});
if (!response.ok) throw new Error(`the Founder acceptance environment did not accept /api/me (${response.status})`);
const body = await response.json();
const principal = body?.principal;
if (!body?.authed || principal?.kind !== "founder" || typeof principal.id !== "string" || !principal.id) {
  throw new Error("the bound acceptance session is not a Founder session");
}
if (expectedId && principal.id !== expectedId) {
  throw new Error("the bound acceptance session belongs to a different Founder");
}

// The ETag is an immutable observation of the actual online response at the
// point of verification.  It is deliberately not misrepresented as a Git SHA.
let deployment = { origin: new URL(origin).origin, observed_at: new Date().toISOString(), etag: null, last_modified: null };
try {
  const home = await fetch(new URL("/", origin), { method: "HEAD", signal: AbortSignal.timeout(15_000) });
  deployment = { ...deployment, etag: home.headers.get("etag"), last_modified: home.headers.get("last-modified") };
} catch { /* principal validation remains the safety boundary */ }

process.stdout.write(`${JSON.stringify({
  principal: { kind: principal.kind, id: principal.id, ref: `principal://${principal.kind}/${encodeURIComponent(principal.id)}` },
  deployment,
})}\n`);
