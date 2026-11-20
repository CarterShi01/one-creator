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

/**
 * A person arrived from an OC that their signed-in Account does not own.
 *
 * This is a browser navigation, so the answer is a page a person can act on
 * rather than a JSON error: it names the Account in use and offers the two
 * things that help. Nothing about the OC is revealed.
 */
export function homeHandoffRefusalPage(email: string) {
  const escaped = email.replaceAll("&", "&amp;").replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  return {
    status: 403,
    headers: {
      "content-type": "text/html; charset=utf-8", "cache-control": "no-store",
      "referrer-policy": "no-referrer", "x-content-type-options": "nosniff",
      "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
    },
    body: `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">`
      + `<title>无法登录这个 OC · ContextOctopus</title>`
      + `<style>body{font:16px/1.6 system-ui,sans-serif;max-width:34rem;margin:12vh auto;padding:0 1.25rem;color:#1d2433}`
      + `h1{font-size:1.5rem;line-height:1.3}.muted{color:#5b6475}a.btn{display:inline-block;margin:.5rem .75rem 0 0;padding:.6rem 1.2rem;`
      + `border:1px solid #c5ccd8;border-radius:.5rem;color:#1d2433;text-decoration:none}hr{margin:2rem 0;border:0;border-top:1px solid #dfe3ea}</style>`
      + `<h1>这个 OC 不属于当前登录的账号</h1>`
      + `<p>你现在登录的是 <strong>${escaped}</strong>。一个 OC 目前只接受认领它的那个账号登录。</p>`
      + `<p class="muted">如果你有另一个账号，请换那个账号再试；否则回到 OC 应用，取消这次连接即可。没有任何内容被更改。</p>`
      + `<p><a class="btn" href="/api/auth/logout">换一个账号</a><a class="btn" href="/account">查看我的 OC</a></p>`
      + `<hr><div lang="en"><h1>This OC does not belong to the account you are signed in with</h1>`
      + `<p>You are signed in as <strong>${escaped}</strong>. For now an OC accepts only the account that claimed it.</p>`
      + `<p class="muted">If you have another account, switch to it and try again; otherwise go back to the OC app and cancel. Nothing was changed.</p>`
      + `<p><a class="btn" href="/api/auth/logout">Use another account</a><a class="btn" href="/account">See my OC</a></p></div></html>`,
  };
}
