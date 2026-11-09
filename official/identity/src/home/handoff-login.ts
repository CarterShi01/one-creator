import { safeReturnTo } from "../identity-client.js";
import { HomeDomainError } from "./errors.js";
import type { OfficialIdentityHandoffService } from "./handoff.js";
import type { HomeService } from "./service.js";

function handoffRequest(returnTo: string | null) {
  const parsed = new URL(safeReturnTo(returnTo), "https://official.invalid");
  if (parsed.pathname !== "/api/home/identity-handoff" || parsed.hash) return null;
  const instanceId = parsed.searchParams.get("instance_id") ?? "";
  const state = parsed.searchParams.get("state") ?? "";
  const nonce = parsed.searchParams.get("nonce") ?? "";
  if (parsed.searchParams.size !== 3
      || !/^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(instanceId)
      || !/^[A-Za-z0-9_-]{32,128}$/.test(state)
      || !/^[A-Za-z0-9_-]{32,128}$/.test(nonce)) {
    throw new HomeDomainError(400, "invalid_identity_handoff", "Identity handoff is invalid.");
  }
  return { instanceId, state, nonce };
}

export function existingHomeHandoffLogin(
  returnTo: string | null, token: string | null, home: HomeService,
  handoff: OfficialIdentityHandoffService,
): string | null {
  const request = handoffRequest(returnTo);
  if (!request) return null;
  const account = home.authenticate(token);
  if (!account) return null;
  const issued = handoff.issue(account.id, request.instanceId, request.nonce);
  const target = new URL(issued.callbackUrl);
  target.searchParams.set("handoff", issued.token);
  target.searchParams.set("state", request.state);
  return target.toString();
}

export function homeHandoffLoginPage(returnTo: string) {
  if (!handoffRequest(returnTo)) throw new Error("invalid handoff login continuation");
  const target = `/api/auth/start?return_to=${encodeURIComponent(returnTo)}`;
  const escapedTarget = target.replaceAll("&", "&amp;").replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  // Commit an official-origin document before resuming: Strict cookies remain
  // withheld throughout a cross-site redirect chain, even in a shared Session.
  // A same-origin meta refresh deliberately avoids executable inline content:
  // the public edge may add a second strict CSP and multiple policies intersect.
  return {
    headers: {
      "content-type": "text/html; charset=utf-8", "cache-control": "no-store",
      "referrer-policy": "no-referrer",
      "content-security-policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    },
    body: `<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=${escapedTarget}"><title>Continue to OC</title><p>Returning to your OC…</p><a href="${escapedTarget}">Continue to OC</a>`,
  };
}
