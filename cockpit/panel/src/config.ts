/**
 * The panel service's configuration, entirely from environment variables —
 * no secret ever enters the repository.
 *
 * This machine is public-facing and holds no private-side credentials. It
 * touches exactly two things: fetching data live from the private side
 * through the tunnel, and a public-facing LLM. The bus path has been
 * removed entirely — the public side no longer holds any copy of
 * private-side data, not even a stale snapshot.
 */

import type { LoginConfig } from "./session.js";
import { parsePartnerLogins, principalLoginEnabled } from "./principal.js";

/**
 * Reads an environment variable, treating an empty string the same as
 * unset.
 *
 * Why this layer is necessary: the compose file passes variables through a
 * default-to-empty substitution, so an unconfigured variable injects an
 * empty string, not undefined — and the nullish-coalescing operator only
 * guards against null/undefined, so parsing an empty string as a number
 * silently produces zero, translating "not configured" into "configured as
 * zero." This has caused a real incident: a bot immediately responding that
 * the question limit was zero characters, with the same root cause also
 * turning a timeout into 0ms, a quota into zero, and a base URL or model
 * name into an empty string.
 *
 * The single source of truth for defaults lives in this file, never
 * duplicated into the compose file — duplication means two places to edit,
 * which inevitably drift.
 */
export function envStr(name: string, dflt: string): string {
  const v = process.env[name];
  return v == null || v.trim() === "" ? dflt : v;
}

/** Same as above, and also falls back to the default on a non-numeric
 value — otherwise NaN could drift into a comparison and make every
 greater-than check silently false. */
export function envNum(name: string, dflt: number): number {
  const v = process.env[name];
  if (v == null || v.trim() === "") return dflt;
  const n = Number(v);
  return Number.isFinite(n) ? n : dflt;
}

/**
 * Panel login, the lock for the browser surface (the machine surface's
 * lock is the access-token list below). Enabled only when both username
 * and password are set — configuring just one counts as unconfigured; a
 * half-open door is not allowed.
 */
const login: LoginConfig = {
  user: process.env.OC_LOGIN_USER ?? "",
  password: process.env.OC_LOGIN_PASSWORD ?? "",
  secret: process.env.OC_SESSION_SECRET ?? "",
  ttlSec: envNum("OC_SESSION_TTL_SEC", 7 * 24 * 3600),
  /** A public deployment must use HTTPS, or the password crosses the
  network in plaintext; disabling this should only happen during local http debugging. */
  cookieSecure: process.env.OC_COOKIE_SECURE !== "0",
  /**
   * A test-only bypass gate, requiring an exact match on the string "1" —
   * not accepting lenient forms like true/yes/on. A switch that can
   * disable authentication should rather cost a person an extra keystroke
   * than be accidentally tripped by a leftover falsy-looking value.
   */
  bypass: process.env.OC_LOGIN_BYPASS === "1",
};

const partners = parsePartnerLogins(process.env.OC_PARTNER_USERS ?? "", login.user);

export const config = {
  /** Local bypass debugging binds to loopback only; a production compose
  file explicitly overrides this to bind all interfaces. */
  host: envStr("OC_PANEL_HOST", "127.0.0.1"),
  port: envNum("OC_PANEL_PORT", 8787),

  /**
   * Application-layer admission, replacing the network-layer admission a
   * tailnet would otherwise provide. Empty means unguarded, acceptable
   * only during local development; a public deployment must set it.
   */
  accessTokens: (process.env.OC_ACCESS_TOKENS ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean),

  login,
  partners,

  /**
   * A signal to the shared admission module: once login is configured, do
   * not fall back to dev mode just because no token list is configured.
   * This machine allows "login enabled, no tokens issued" — the panel
   * serves people, tokens serve hands, and not every deployment needs the latter.
   */
  guardedElsewhere: principalLoginEnabled(login, partners),

  /**
   * The panel no longer holds any LLM provider config — the base URL, API
   * key, model name, timeout, answer-token cap, and quota were all removed
   * along with the local orchestrator, and their corresponding environment
   * variables can be dropped from any deployment.
   *
   * Only a max-input-chars limit remains, and it no longer guards against
   * a runaway billing prompt — it caps the public entry point's request
   * body size. Both the relay and the interjection path forward this text
   * to the backend unchanged, and without a cap, an unbounded string would
   * be forwarded straight into the private side. This is entry-point
   * hygiene, not a cost gate.
   */
  input: {
    maxInputChars: envNum("OC_PANEL_MAX_INPUT_CHARS", 4000),
  },
};

/** Dev mode means no lock at all is configured — neither login nor an
 admission token list. */
export function isDev(): boolean {
  return config.accessTokens.length === 0 && !config.guardedElsewhere;
}