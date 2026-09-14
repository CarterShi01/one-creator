/** Browser-cookie transport for Account-issued opaque sessions. */

export interface LoginConfig {
  ttlSec: number;
  cookieSecure: boolean;
}

export const SESSION_COOKIE = "oc_session";

export interface AsyncTtlCache<T> {
  get(key: string, load: () => Promise<T | null>): Promise<T | null>;
  delete(key: string): void;
  deleteWhere(predicate: (value: T) => boolean): void;
}

/**
 * Small bounded cache for live Account-backed browser sessions.
 *
 * Nulls and failures are never cached: an unavailable Account authority must
 * recover immediately. Concurrent misses share one request so a page loading
 * several resources does not fan the same session verification out upstream.
 */
export function createAsyncTtlCache<T>(options: {
  ttlMs: number;
  maxEntries: number;
  clock?: () => number;
}): AsyncTtlCache<T> {
  const ttlMs = Math.max(1, Math.floor(options.ttlMs));
  const maxEntries = Math.max(1, Math.floor(options.maxEntries));
  const clock = options.clock ?? Date.now;
  const values = new Map<string, { value: T; expiresAt: number }>();
  const pending = new Map<string, Promise<T | null>>();

  return {
    async get(key, load) {
      const now = clock();
      const cached = values.get(key);
      if (cached && cached.expiresAt > now) return cached.value;
      if (cached) values.delete(key);

      const existing = pending.get(key);
      if (existing) return existing;

      const request = load();
      pending.set(key, request);
      try {
        const value = await request;
        if (value !== null) {
          while (values.size >= maxEntries) {
            const oldest = values.keys().next().value;
            if (oldest === undefined) break;
            values.delete(oldest);
          }
          values.set(key, { value, expiresAt: clock() + ttlMs });
        }
        return value;
      } finally {
        if (pending.get(key) === request) pending.delete(key);
      }
    },
    delete(key) {
      values.delete(key);
    },
    deleteWhere(predicate) {
      for (const [key, entry] of values) {
        if (predicate(entry.value)) values.delete(key);
      }
    },
  };
}

export function sessionCookie(token: string, cfg: LoginConfig): string {
  const attrs = [
    `${SESSION_COOKIE}=${token}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Strict",
    `Max-Age=${cfg.ttlSec}`,
  ];
  if (cfg.cookieSecure) attrs.push("Secure");
  return attrs.join("; ");
}

export function clearedCookie(cfg: LoginConfig): string {
  const attrs = [`${SESSION_COOKIE}=`, "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age=0"];
  if (cfg.cookieSecure) attrs.push("Secure");
  return attrs.join("; ");
}

export function cookieFrom(header: string | string[] | undefined, name: string): string | null {
  const raw = Array.isArray(header) ? header.join("; ") : header;
  if (!raw) return null;
  for (const part of raw.split(";")) {
    const eq = part.indexOf("=");
    if (eq >= 0 && part.slice(0, eq).trim() === name) return part.slice(eq + 1).trim() || null;
  }
  return null;
}

export interface LoginThrottle {
  blockedFor(identity: string, now?: number): number;
  fail(identity: string, now?: number): void;
  reset(identity: string): void;
}

const MAX_SOURCES = 1024;

export function createLoginThrottle(maxFails = 8, windowMs = 300_000): LoginThrottle {
  const failures = new Map<string, { count: number; startedAt: number }>();
  const active = (identity: string, now: number) => {
    const window = failures.get(identity);
    if (window && now - window.startedAt >= windowMs) {
      failures.delete(identity);
      return undefined;
    }
    return window;
  };
  return {
    blockedFor(identity, now = Date.now()) {
      const window = active(identity, now);
      return !window || window.count < maxFails
        ? 0
        : Math.max(1, Math.ceil((window.startedAt + windowMs - now) / 1000));
    },
    fail(identity, now = Date.now()) {
      const window = active(identity, now);
      if (window) window.count += 1;
      else {
        if (failures.size >= MAX_SOURCES) failures.clear();
        failures.set(identity, { count: 1, startedAt: now });
      }
    },
    reset(identity) { failures.delete(identity); },
  };
}
