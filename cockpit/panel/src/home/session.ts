export const HOME_SESSION_COOKIE = "oc_home_session";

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

