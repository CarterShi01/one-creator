import { createHash, timingSafeEqual } from "node:crypto";

/**
 * Application-layer admission: the public-side counterpart of the private
 * side's admission module.
 *
 * The small piece of code two services are allowed to share: the panel
 * service and the public gateway have different audiences but guard the same
 * lock. Forking the lock would blur the sanitization boundary.
 *
 * A tailnet provides network-layer admission; once content moves onto the
 * public side, it needs an application-layer equivalent. The split is fixed
 * on the private side: the private side holds plaintext only once, as
 * `generate()`'s return value, and the list it publishes carries only
 * sha256 hashes. The public side gets only the hash list and computes a
 * hash on the fly to compare against an incoming token — a compromised
 * public machine yields no usable key, only a pile of hashes.
 *
 * The list source is a tunnel fetch, not a bus mailbox. Before the tunnel,
 * transporting a list of hashes needed a whole separate git repo, a deploy
 * key, and a ten-minute cron — pure leftover from the design that predates
 * the tunnel. Revoking a token used to take up to ten minutes to propagate;
 * now it takes at most 60 seconds, this module's own cache, effective the
 * moment the source changes.
 *
 * This module reads no configuration of its own: configuration belongs to
 * each service, and the lock only compares. The dependency direction always
 * points here, never outward, or the two services would be implicitly
 * coupled through shared configuration.
 */

export interface AdmissionOptions {
  /** Account's hash-only public Hand admission endpoint on OC App. */
  admissionUrl: string;
  /** Locally allowed plaintext tokens in addition to the list. Empty means dev
  mode, unguarded; a public deployment must set it. */
  accessTokens: string[];
  /**
   * Set true when this service has its own separate gatekeeper (the panel's
   * login session).
   *
   * Without this, a deployment that enables login but issues no tokens would
   * fall back to dev mode purely because the token list is empty, and the
   * lock would be installed but do nothing. The dev-mode criterion must be
   * "no lock at all is configured", not "this particular lock is not".
   */
  guardedElsewhere?: boolean;
}

/**
 * The identity resolved from one key.
 *
 * An empty `user` means a legacy key, one whose private-side entry carries
 * no user field. It still passes admission — existing hands must not be
 * collectively locked out by a release — but resolves no identity, and the
 * caller decides what to do with that.
 */
export interface HandIdentity {
  /** Who this key belongs to; `""` means an unattributed legacy key. */
  user: string;
  /** The engine short name; `""` means undeclared. */
  engine: string;
}

const CACHE_MS = 60_000;
// An unknown token may have been issued moments after the current snapshot.
// Recheck at most four times per second so first use is immediate without
// allowing random Bearer values to hammer the private admission endpoint.
const UNKNOWN_TOKEN_CACHE_MS = 250;
/**
 * How long the previous list stays usable when the fetch fails.
 *
 * Not immediate fail-closed (zero keys on failure): that would report a
 * private-side outage as 401 unauthorized, sending a hand to check its own
 * token — the wrong direction entirely. Letting it through to the proxy
 * layer produces an honest 503, the correct diagnosis.
 *
 * Not indefinite reuse either: if just the admission route breaks while the
 * rest of Distribution is fine, reusing forever would mean a revocation never
 * takes effect. Ten minutes is the upper bound, matching what it replaced.
 */
const STALE_MS = 10 * 60_000;

/** hash → identity. When the private side published only bare keys, the value
 is `{user:"",engine:""}`. */
type HashMap = Map<string, HandIdentity>;

const cache = new Map<string, { map: HashMap; at: number; fresh: boolean }>();

function sha256(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

const HEX = /^[0-9a-f]{64}$/;

/**
 * Parse both shapes of `/admission`: `principals: [{h,u,e}]` (the current
 * shape, with identity, preferred) and `keys: ["<hex>"]` (the older shape,
 * hashes only, identity empty).
 *
 * Accepting both is deliberate: the public gateway and private Distribution do
 * not deploy together, running on different machines. Accepting only the
 * new shape would 401 everyone during the deployment version-skew window;
 * accepting only the old one would never resolve a user. The private side
 * publishes both, and this accepts both, so either direction of version skew
 * still works.
 *
 * Shape gate: a hash must be 64-character lowercase hex — it feeds a hex
 * buffer parse, and non-hex input would silently parse into a short buffer,
 * making the length comparison in the hash equality check meaningless.
 */
function parseAdmission(doc: unknown): HashMap {
  const map: HashMap = new Map();
  if (doc == null || typeof doc !== "object") return map;
  const source = doc as { keys?: unknown; principals?: unknown };

  if (Array.isArray(source.principals)) {
    for (const row of source.principals) {
      if (row == null || typeof row !== "object") continue;
      const { h, u, e } = row as { h?: unknown; u?: unknown; e?: unknown };
      if (typeof h !== "string" || !HEX.test(h)) continue;
      map.set(h, {
        user: typeof u === "string" ? u : "",
        engine: typeof e === "string" ? e : "",
      });
    }
    if (map.size > 0) return map;
  }

  if (Array.isArray(source.keys)) {
    for (const h of source.keys) {
      if (typeof h === "string" && HEX.test(h) && !map.has(h)) {
        map.set(h, { user: "", engine: "" });
      }
    }
  }
  return map;
}

async function loadHashes(admissionUrl: string, maximumAge = CACHE_MS): Promise<HashMap> {
  const key = admissionUrl.replace(/\/+$/, "");
  const hit = cache.get(key);
  if (hit && hit.fresh && Date.now() - hit.at < maximumAge) return hit.map;

  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), 5_000);
  try {
    const r = await fetch(`${key}/admission`, { signal: ac.signal, headers: { accept: "application/json" } });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const map = parseAdmission(await r.json());
    cache.set(key, { map, at: Date.now(), fresh: true });
    return map;
  } catch {
    // fetch failed: reuse the previous list within the staleness window, then
    // fail-closed
    if (hit && Date.now() - hit.at < STALE_MS) {
      cache.set(key, { map: hit.map, at: hit.at, fresh: false });
      return hit.map;
    }
    return new Map();
  } finally {
    clearTimeout(timer);
  }
}

/** Constant-time comparison, avoiding a per-character early exit that leaks information. */
function sameHash(a: string, b: string): boolean {
  const x = Buffer.from(a, "hex");
  const y = Buffer.from(b, "hex");
  return x.length === y.length && timingSafeEqual(x, y);
}

/** No admission configured at all means local dev mode. A public deployment
 must configure it, or it is unguarded. */
export function isDev(opts: AdmissionOptions): boolean {
  return !opts.guardedElsewhere && opts.accessTokens.length === 0;
}

export async function verify(token: string | null, opts: AdmissionOptions): Promise<boolean> {
  return (await resolve(token, opts)) !== null;
}

/**
 * The identity-carrying version of `verify`, returning who a passing key
 * belongs to.
 *
 * `verify` is now its boolean projection, so the two can never disagree —
 * same code underneath. Kept separate because callers differ: a pure gate
 * only cares whether it passes, `identityOf` needs the identity.
 *
 * Three ways to pass, three different identities: a local access token
 * matches → `{user:"",engine:""}`, since a deployment-level plaintext token
 * belongs to no user by definition; a current-shape list entry → the real
 * user; a legacy list entry → `{user:""}`, passing admission with no
 * identity.
 *
 * Dev mode (no lock configured at all) also returns `{user:""}` rather than
 * some default user — defaulting an unrecognized caller to the founder is a
 * disaster under multiple users, and this discipline is pinned at the
 * lowest level to prevent it.
 */
export async function resolve(
  token: string | null,
  opts: AdmissionOptions,
): Promise<HandIdentity | null> {
  if (isDev(opts)) return { user: "", engine: "" };
  if (!token) return null;

  const h = sha256(token);
  if (opts.accessTokens.some((t) => sameHash(sha256(t), h))) return { user: "", engine: "" };

  if (!opts.admissionUrl) return null;
  for (const [known, identity] of await loadHashes(opts.admissionUrl)) {
    if (sameHash(known, h)) return identity;
  }
  const cacheKey = opts.admissionUrl.replace(/\/+$/, "");
  if (!cache.get(cacheKey)?.fresh) return null;
  // Enrollment writes Account authority before the Agent starts its first
  // MCP process. A normal 60-second cache would reject that brand-new Hand
  // until a later conversation. Refresh an old-enough snapshot once on miss.
  for (const [known, identity] of await loadHashes(opts.admissionUrl, UNKNOWN_TOKEN_CACHE_MS)) {
    if (sameHash(known, h)) return identity;
  }
  return null;
}

/** For selftests only: feed an `/admission` document directly and get the
 parsed hash→identity table. */
export function _parseAdmission(doc: unknown): HashMap {
  return parseAdmission(doc);
}

/** Extract a token from request headers: `Authorization: Bearer <token>` or
 `X-OC-Token`. */
export function tokenFrom(headers: NodeJS.Dict<string | string[]>): string | null {
  const auth = headers.authorization;
  const raw = Array.isArray(auth) ? auth[0] : auth;
  if (raw?.startsWith("Bearer ")) return raw.slice(7).trim();

  const alt = headers["x-oc-token"];
  const v = Array.isArray(alt) ? alt[0] : alt;
  return v?.trim() || null;
}

/** For selftests only: clear the list cache so the next `verify` really
 fetches upstream. */
export function _resetCache(): void {
  cache.clear();
}
