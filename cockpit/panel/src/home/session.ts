import { createHash, randomBytes } from "node:crypto";
import type { MutableOfficialHomeState } from "./repository.js";

export const HOME_SESSION_COOKIE = "oc_home_session";

export function appendHomeSession(
  state: MutableOfficialHomeState,
  accountId: string,
  ttlSec: number,
  clock: () => number = Date.now,
  random: (size: number) => Buffer = randomBytes,
): string {
  if (!Number.isSafeInteger(ttlSec) || ttlSec < 60 || ttlSec > 31 * 24 * 3600
      || !state.accounts.some((account) => account.id === accountId)) {
    throw new Error("invalid official session");
  }
  const now = clock();
  const token = `home1.${random(32).toString("base64url")}`;
  state.sessions = state.sessions.filter((session) => Date.parse(session.expiresAt) > now);
  state.sessions.push({
    digest: createHash("sha256").update(token).digest("hex"),
    accountId,
    createdAt: new Date(now).toISOString(),
    expiresAt: new Date(now + ttlSec * 1000).toISOString(),
  });
  return token;
}

export function homeSessionCookie(token: string, ttlSec: number, secure: boolean): string {
  return [
    `${HOME_SESSION_COOKIE}=${token}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Strict",
    `Max-Age=${ttlSec}`,
    ...(secure ? ["Secure"] : []),
  ].join("; ");
}

export function clearedHomeSessionCookie(secure: boolean): string {
  return [
    `${HOME_SESSION_COOKIE}=`,
    "Path=/",
    "HttpOnly",
    "SameSite=Strict",
    "Max-Age=0",
    ...(secure ? ["Secure"] : []),
  ].join("; ");
}
