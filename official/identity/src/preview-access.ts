import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";

export const PREVIEW_ACCESS_COOKIE = "oc_preview_access";

export interface PreviewAccessConfig {
  readonly codeSha256: string;
  readonly sessionSecretBase64: string;
  readonly ttlSec: number;
  readonly cookieSecure: boolean;
}

interface FailureWindow {
  failures: number;
  startedAt: number;
  lockedUntil: number;
}

export interface PreviewAccessResult {
  readonly allowed: boolean;
  readonly retryAfterSec?: number;
}

const FAILURE_WINDOW_MS = 15 * 60 * 1_000;
const MAX_FAILURES = 8;
const MAX_TRACKED_CLIENTS = 10_000;

function decodeSecret(value: string): Buffer {
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(value)) throw new Error("OC_PREVIEW_SESSION_SECRET_B64 must be base64");
  const secret = Buffer.from(value, "base64");
  if (secret.length < 32 || secret.toString("base64").replace(/=+$/, "") !== value.replace(/=+$/, "")) {
    throw new Error("OC_PREVIEW_SESSION_SECRET_B64 must contain at least 32 random bytes");
  }
  return secret;
}

function safeEqual(left: Buffer, right: Buffer): boolean {
  return left.length === right.length && timingSafeEqual(left, right);
}

/** Stateless, server-side access gate for the temporary private preview. */
export class PreviewAccessGate {
  readonly ttlSec: number;
  readonly cookieSecure: boolean;
  private readonly codeDigest: Buffer;
  private readonly sessionSecret: Buffer;
  private readonly failures = new Map<string, FailureWindow>();

  constructor(config: PreviewAccessConfig) {
    if (!/^[0-9a-f]{64}$/.test(config.codeSha256)) {
      throw new Error("OC_PREVIEW_ACCESS_CODE_SHA256 must be one lowercase SHA-256 digest");
    }
    if (!Number.isSafeInteger(config.ttlSec) || config.ttlSec < 300 || config.ttlSec > 30 * 24 * 3600) {
      throw new Error("OC_PREVIEW_SESSION_TTL_SEC must be between 300 and 2592000 seconds");
    }
    this.codeDigest = Buffer.from(config.codeSha256, "hex");
    this.sessionSecret = decodeSecret(config.sessionSecretBase64);
    this.ttlSec = config.ttlSec;
    this.cookieSecure = config.cookieSecure;
  }

  authorize(code: string, clientId: string, now = Date.now()): PreviewAccessResult {
    const key = clientId.slice(0, 128) || "unknown";
    const current = this.failures.get(key);
    if (current?.lockedUntil && current.lockedUntil > now) {
      return { allowed: false, retryAfterSec: Math.ceil((current.lockedUntil - now) / 1_000) };
    }

    const normalized = code.trim();
    const supplied = normalized.length <= 256
      ? createHash("sha256").update(normalized, "utf8").digest()
      : Buffer.alloc(this.codeDigest.length);
    if (safeEqual(supplied, this.codeDigest)) {
      this.failures.delete(key);
      return { allowed: true };
    }

    const window = !current || now - current.startedAt >= FAILURE_WINDOW_MS
      ? { failures: 0, startedAt: now, lockedUntil: 0 }
      : current;
    window.failures += 1;
    if (window.failures >= MAX_FAILURES) window.lockedUntil = now + FAILURE_WINDOW_MS;
    this.failures.set(key, window);
    this.prune(now);
    return window.lockedUntil > now
      ? { allowed: false, retryAfterSec: Math.ceil((window.lockedUntil - now) / 1_000) }
      : { allowed: false };
  }

  sessionCookie(now = Date.now()): string {
    const expiresAt = Math.floor(now / 1_000) + this.ttlSec;
    const unsigned = `v1.${expiresAt}.${randomBytes(18).toString("base64url")}`;
    const signature = createHmac("sha256", this.sessionSecret).update(unsigned).digest("base64url");
    return [
      `${PREVIEW_ACCESS_COOKIE}=${unsigned}.${signature}`,
      "Path=/",
      `Max-Age=${this.ttlSec}`,
      "HttpOnly",
      "SameSite=Lax",
      ...(this.cookieSecure ? ["Secure"] : []),
    ].join("; ");
  }

  accepts(cookieValue: string | null, now = Date.now()): boolean {
    if (!cookieValue || cookieValue.length > 512) return false;
    const parts = cookieValue.split(".");
    if (parts.length !== 4 || parts[0] !== "v1" || !/^\d{10}$/.test(parts[1] ?? "")
        || !/^[A-Za-z0-9_-]{24}$/.test(parts[2] ?? "")
        || !/^[A-Za-z0-9_-]{43}$/.test(parts[3] ?? "")) return false;
    const expiresAt = Number(parts[1]);
    const nowSec = Math.floor(now / 1_000);
    if (!Number.isSafeInteger(expiresAt) || expiresAt <= nowSec || expiresAt > nowSec + this.ttlSec + 60) {
      return false;
    }
    const unsigned = parts.slice(0, 3).join(".");
    const expected = createHmac("sha256", this.sessionSecret).update(unsigned).digest();
    const supplied = Buffer.from(parts[3]!, "base64url");
    return safeEqual(supplied, expected);
  }

  private prune(now: number): void {
    if (this.failures.size <= MAX_TRACKED_CLIENTS) return;
    for (const [key, window] of this.failures) {
      if (now - Math.max(window.startedAt, window.lockedUntil) >= FAILURE_WINDOW_MS) this.failures.delete(key);
      if (this.failures.size <= MAX_TRACKED_CLIENTS) return;
    }
    while (this.failures.size > MAX_TRACKED_CLIENTS) {
      const oldest = this.failures.keys().next().value as string | undefined;
      if (!oldest) return;
      this.failures.delete(oldest);
    }
  }
}
