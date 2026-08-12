import { createHash, createHmac, timingSafeEqual } from "node:crypto";

/**
 * Panel login: username plus password, backed by an HMAC-signed cookie
 * session.
 *
 * The panel service grows its own lock rather than reusing the admission
 * token, because the two locks guard two different audiences. An admission
 * token is issued to machines — hands, bots, scripts — and is destined to
 * live in a config file or a curl command line. The panel's audience is a
 * person and a browser: a person will not paste a 64-character hex string,
 * and a browser should not keep a long-lived credential somewhere JS can read
 * it. Forcing a person through the machine lock only ends with that token
 * saved in localStorage, where it is neither a proper machine credential nor
 * a proper session.
 *
 * So the split is: machines use the bearer token, people use a login
 * session (an HttpOnly cookie). Both legs sit side by side on the admission
 * gate, either passing lets the request through, and neither configured
 * means dev mode.
 *
 * The session itself is never persisted and never stored in a table: the
 * token is `payload.hmac`, and the server keeps only the signing key. This is
 * deliberate — this runs on a public machine, and with no session table
 * there is no session table to be read, and no persistence to think about on
 * restart. The cost is that a single session cannot be revoked individually;
 * the gain is statelessness. Revoking everything is one step: change the
 * password (the default key derives from it) or the session secret, and
 * every session invalidates at once.
 *
 * Zero dependencies, the same discipline as elsewhere on this machine: one
 * fewer package is one less supply-chain attack surface.
 */

export interface LoginConfig {
  /** The panel username. Login is enabled only when both this and the password
  are non-empty. */
  user: string;
  /** The panel password. Plaintext exists only in this machine's environment,
  never in the repo, the snapshot, or the private side. */
  password: string;
  /** The cookie signing key; left empty it derives from username plus
  password, so changing the password invalidates every existing session. */
  secret: string;
  /** Session lifetime in seconds. */
  ttlSec: number;
  /** Whether the cookie carries `Secure`. Must be on in public, or the password
  and session cross the network in the clear; off only for local http debugging. */
  cookieSecure: boolean;
  /**
   * A test-environment bypass switch. On, login does not exist at all — not
   * "required but unchecked", treated as never configured.
   *
   * One switch turning off the whole leg rather than another `if` inside the
   * admission gate: the latter would produce a contradictory state where
   * `/api/me` says login is required while the gate lets everything through,
   * and the frontend would show a login page that logging in cannot change
   * anything about. The most harmful thing in a test environment is not being
   * unguarded, it is the story and the behaviour disagreeing.
   *
   * It also turns off token guarding elsewhere, letting everything through
   * when no token is configured either — exactly what the tests want, and
   * exactly why it must never appear in a public deployment: the startup log
   * shouts about it, `/api/me` tells the frontend, and the top bar carries a
   * permanent no-login badge. All three guard against the same thing: forgetting
   * to turn it off.
   */
  bypass: boolean;
}

export const SESSION_COOKIE = "oc_session";

/** Login is on only when both username and password are configured; half
 configured means unconfigured — no half-open door. Bypass overrides to always unconfigured. */
export function loginEnabled(cfg: LoginConfig): boolean {
  return !cfg.bypass && Boolean(cfg.user && cfg.password);
}

function keyOf(cfg: LoginConfig): Buffer {
  return createHash("sha256")
    .update(cfg.secret || `${cfg.user}\n${cfg.password}`, "utf8")
    .digest();
}

function sign(payload: string, cfg: LoginConfig): string {
  return createHmac("sha256", keyOf(cfg)).update(payload, "utf8").digest("base64url");
}

/**
 * Constant-time comparison. Hashing both sides first makes even a different
 * length take the same path — an early exit per character would leak "how
 * many leading characters matched" through timing, handing an attacker a
 * character-by-character progress bar.
 */
function sameSecret(a: string, b: string): boolean {
  const x = createHash("sha256").update(a, "utf8").digest();
  const y = createHash("sha256").update(b, "utf8").digest();
  return timingSafeEqual(x, y);
}

/** Verify username plus password, comparing both fully before combining rather
 than short-circuiting — a short circuit would let username correctness be probed. */
export function credentialsOk(user: string, password: string, cfg: LoginConfig): boolean {
  const u = sameSecret(user, cfg.user);
  const p = sameSecret(password, cfg.password);
  return u && p;
}

/** Issue a session token: signed only, never encrypted — it carries no secret,
 only who and when. */
export function issueSession(cfg: LoginConfig): string {
  const payload = Buffer.from(JSON.stringify({ u: cfg.user, t: Date.now() }), "utf8").toString("base64url");
  return `${payload}.${sign(payload, cfg)}`;
}

/**
 * The claims a session carries.
 *
 * `r` (role) and `e` (session_epoch) are fetched from the private-side user
 * table at login time and signed into the payload.
 *
 * Role is signed in rather than queried every request because the panel runs
 * on a public machine with no access to the user table, and a query per
 * request would turn every page load into N tunnel round trips. The
 * signature already guarantees it cannot be tampered with — exactly what a
 * signed session is for.
 *
 * The epoch is signed in too, as the criterion for kicking a user out: the
 * session stays stateless, and kicking someone out means bumping their epoch
 * in the user table, so an old session's signed epoch no longer matches at
 * verification time. The cost is one cacheable query for the current epoch,
 * on the same SLA as admission revocation.
 */
export interface SessionClaims {
  user: string;
  role: "owner" | "member";
  epoch: number;
  issuedAt: number;
}

/** Issue a session carrying claims. `cfg` supplies only the key and TTL;
 identity comes from `claims`. */
export function issueClaims(
  claims: Omit<SessionClaims, "issuedAt">,
  cfg: LoginConfig,
): string {
  const body = { u: claims.user, r: claims.role, e: claims.epoch, t: Date.now() };
  const payload = Buffer.from(JSON.stringify(body), "utf8").toString("base64url");
  return `${payload}.${sign(payload, cfg)}`;
}

/**
 * Verify the signature and extract claims. A bad signature, expiry, or wrong
 * shape all return null.
 *
 * The key difference from the older `sessionUser()`: `cfg.user` is never
 * compared. That comparison belonged to a single-user era, requiring the
 * session's name to equal the one env-configured name — under multiple
 * users each person's name differs, and comparing it would let only one
 * person ever log in. Identity's truth is guaranteed by the signature, not by env.
 */
export function sessionClaims(token: string | null, cfg: LoginConfig): SessionClaims | null {
  if (!token) return null;

  const dot = token.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = token.slice(0, dot);
  const mac = token.slice(dot + 1);

  // verify the signature before parsing: an unverified payload is
  // attacker-controlled input
  if (!sameSecret(sign(payload, cfg), mac)) return null;

  try {
    const c = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as Record<string, unknown>;
    if (typeof c.u !== "string" || typeof c.t !== "number") return null;
    if (c.r !== "owner" && c.r !== "member") return null;
    if (typeof c.e !== "number" || !Number.isFinite(c.e)) return null;
    if (Date.now() - c.t >= cfg.ttlSec * 1000) return null;
    return { user: c.u, role: c.r, epoch: c.e, issuedAt: c.t };
  } catch {
    return null;
  }
}

/** Verify a session, returning the username on success or null. A bad
 signature, expiry, or a since-changed username all fail. */
export function sessionUser(token: string | null, cfg: LoginConfig): string | null {
  if (!token) return null;

  const dot = token.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = token.slice(0, dot);
  const mac = token.slice(dot + 1);

  // verify the signature before parsing: an unverified payload must never reach
  // any logic downstream of JSON.parse
  if (!sameSecret(sign(payload, cfg), mac)) return null;

  try {
    const claims = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as { u?: unknown; t?: unknown };
    if (typeof claims.u !== "string" || typeof claims.t !== "number") return null;
    if (claims.u !== cfg.user) return null; // a changed username invalidates the old session
    if (Date.now() - claims.t >= cfg.ttlSec * 1000) return null;
    return claims.u;
  } catch {
    return null;
  }
}

/**
 * The `Set-Cookie` string. None of its three attributes is decorative:
 * `HttpOnly` keeps JS from reading it, so XSS cannot steal the session;
 * `SameSite=Strict` means a cross-site request carries no cookie, this
 * service's CSRF defence, since the panel has write endpoints that would
 * otherwise be a ready-made cross-site write card; `Secure` restricts it to
 * HTTPS.
 */
export function sessionCookie(token: string, cfg: LoginConfig): string {
  const attrs = [`${SESSION_COOKIE}=${token}`, "Path=/", "HttpOnly", "SameSite=Strict", `Max-Age=${cfg.ttlSec}`];
  if (cfg.cookieSecure) attrs.push("Secure");
  return attrs.join("; ");
}

export function clearedCookie(cfg: LoginConfig): string {
  const attrs = [`${SESSION_COOKIE}=`, "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age=0"];
  if (cfg.cookieSecure) attrs.push("Secure");
  return attrs.join("; ");
}

/** Extract one cookie from the Cookie header. No cookie-parsing package is
 pulled in; this much work does not justify a supply-chain surface. */
export function cookieFrom(header: string | string[] | undefined, name: string): string | null {
  const raw = Array.isArray(header) ? header.join("; ") : header;
  if (!raw) return null;

  for (const part of raw.split(";")) {
    const eq = part.indexOf("=");
    if (eq < 0) continue;
    if (part.slice(0, eq).trim() === name) return part.slice(eq + 1).trim() || null;
  }
  return null;
}

/**
 * Login-failure throttling — a password is a brute-forceable credential in a
 * way a token is not, so it needs its own gate.
 *
 * Only failures are counted, clearing on success, so normal use never
 * touches it. Bucketed only by source, with no global cap: a global gate
 * would let an attacker lock the founder out with requests guaranteed to
 * fail, turning the rate limiter itself into a denial-of-service surface. It
 * throttles the rate rather than locking anything out entirely.
 *
 * Behind a reverse proxy the remote address collapses to one bucket for the
 * whole machine; that still caps the brute-force rate to N per window, at
 * the cost of the founder waiting a few minutes in the same window, not
 * being locked out. `X-Forwarded-For` is never trusted, since a requester
 * can forge it, and trusting it would let this gate be bypassed with one header.
 */
export interface LoginThrottle {
  /** Seconds still to wait; 0 means allowed. */
  blockedFor(identity: string, now?: number): number;
  fail(identity: string, now?: number): void;
  reset(identity: string): void;
}

/** A cap on the source table: the bucketing dimension itself must not become a
 memory amplifier. */
const MAX_SOURCES = 1024;

export function createLoginThrottle(maxFails = 8, windowMs = 300_000): LoginThrottle {
  const fails = new Map<string, { count: number; startedAt: number }>();

  function roll(identity: string, now: number): { count: number; startedAt: number } | undefined {
    const w = fails.get(identity);
    if (w && now - w.startedAt >= windowMs) {
      fails.delete(identity);
      return undefined;
    }
    return w;
  }

  return {
    blockedFor(identity, now = Date.now()) {
      const w = roll(identity, now);
      if (!w || w.count < maxFails) return 0;
      return Math.max(1, Math.ceil((w.startedAt + windowMs - now) / 1000));
    },

    fail(identity, now = Date.now()) {
      const w = roll(identity, now);
      if (w) {
        w.count += 1;
        return;
      }
      if (fails.size >= MAX_SOURCES) fails.clear();
      fails.set(identity, { count: 1, startedAt: now });
    },

    reset(identity) {
      fails.delete(identity);
    },
  };
}
