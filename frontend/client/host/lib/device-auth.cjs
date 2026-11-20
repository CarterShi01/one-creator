"use strict";

// Desktop sign-in against the connected OC server (RFC 8252 loopback + PKCE).
// The system browser signs in on the server, which redirects a one-time code
// to a single-use loopback listener; the code is exchanged for a per-device
// application session.  The official website is never contacted directly.
//
// "Signed in" is only ever the result of that exchange followed by a
// successful write to the OS credential store. Nothing a page, a link or a
// person's click says can stand in for it.

const crypto = require("node:crypto");
const http = require("node:http");
const os = require("node:os");

const CALLBACK_PATH = "/oc-client/callback";
const FLOW_TIMEOUT_MS = 10 * 60 * 1000;

function base64url(buffer) { return Buffer.from(buffer).toString("base64url"); }

/**
 * A readable, per-install device label. The suffix keeps two machines with the
 * same hostname from replacing each other's sign-in (labels are unique per owner).
 */
function deviceLabel(hostname = os.hostname(), platform = process.platform, installId = "") {
  const base = String(hostname || "device").toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^[^a-z0-9]+/, "");
  const suffix = /^[a-f0-9]{6,}$/.test(installId) ? `-${installId.slice(0, 6)}` : "";
  const prefix = `oc-${platform === "darwin" ? "mac" : platform === "win32" ? "win" : platform}-${base || "device"}`;
  return `${prefix.slice(0, 48 - suffix.length)}${suffix}`;
}

function page(title, detail) {
  const escape = (value) => String(value).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" })[char]);
  return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>${escape(title)}</title>`
    + `<body style="font:16px system-ui;max-width:32rem;margin:15vh auto;padding:0 1rem"><h1>${escape(title)}</h1>`
    + `<p>${escape(detail)}</p></body></html>`;
}

/** Why a sign-in ended without a credential; the interface words each one. */
const FAILURES = Object.freeze({
  cancelled: "登录已取消。",
  superseded: "已取消上一次登录。",
  timeout: "登录已超时，请重试。",
  access_denied: "你在浏览器中选择了不允许，这台电脑没有连接。",
  identity_not_linked: "这个账号不是这个 OC 的所有者，无法连接。请换用认领这个 OC 的账号。",
  sign_in_failed: "浏览器中的登录没有完成，请重试。",
  account_not_active: "账户未启用，无法登录。",
  exchange_failed: "登录未完成，请重试。",
  connection_changed: "登录已取消或连接已改变。",
  browser_unavailable: "无法打开系统浏览器。",
  keychain_unavailable: "系统钥匙串不可用，无法安全保存登录状态。",
});
/** Reasons the server may send back to the loopback listener instead of a code. */
const RETURNED_ERRORS = new Set(["access_denied", "identity_not_linked", "sign_in_failed"]);

function failure(code, cause) {
  const error = new Error(FAILURES[code] ?? FAILURES.exchange_failed, cause ? { cause } : undefined);
  error.code = Object.hasOwn(FAILURES, code) ? code : "exchange_failed";
  return error;
}

function createDeviceAuth({
  fetch, openBrowser, store, onChange = () => {}, random = crypto.randomBytes, label = deviceLabel(),
  timeoutMs = FLOW_TIMEOUT_MS, log = () => {},
}) {
  let pending = null;
  /** The last sign-in that ended without a credential, per origin, until the next attempt. */
  const failures = new Map();

  /** One secret-free stage record: never a code, state, verifier, token or account. */
  function record(stage, result, code = null) {
    try { log({ event: "device-auth", stage, result, code }); } catch { /* logging must not break sign-in */ }
  }

  function state(origin) {
    if (pending && pending.origin === origin) return { phase: "waiting", origin };
    const saved = origin ? store.get(origin) : null;
    if (saved) return { phase: "signed_in", origin, account: saved.account, label: saved.label };
    const failed = origin ? failures.get(origin) : null;
    return { phase: "signed_out", origin: origin ?? null, ...(failed ? { failure: failed } : {}) };
  }

  function finish(result, flowId = pending?.flowId) {
    if (!pending || pending.flowId !== flowId) return;
    const current = pending;
    pending = null;
    clearTimeout(current.timer);
    current.server.close();
    if (result instanceof Error) {
      failures.set(current.origin, result.code ?? "exchange_failed");
      record("finished", "failed", result.code ?? "exchange_failed");
    } else failures.delete(current.origin);
    onChange(state(current.origin));
    if (result instanceof Error) current.reject(result); else current.resolve(result);
  }

  async function exchange(origin, code, verifier, flowId) {
    const response = await fetch(`${origin}/v1/auth/client/exchange`, {
      method: "POST", headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify({ code, code_verifier: verifier }), redirect: "manual",
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok || body.ok !== true || typeof body.token !== "string") {
      record("code_exchange", "failed", body.error === "account_not_active" ? "account_not_active" : "exchange_failed");
      throw failure(body.error === "account_not_active" ? "account_not_active" : "exchange_failed");
    }
    record("code_exchange", "ok");
    if (pending?.flowId !== flowId) {
      try {
        const revoked = await fetch(`${origin}/v1/auth/client/revoke`, {
          method: "POST", headers: { authorization: `Bearer ${body.token}`, accept: "application/json" }, redirect: "manual",
        });
        if (!revoked.ok) console.warn("OC cancelled sign-in: server revocation unconfirmed");
      } catch { console.warn("OC cancelled sign-in: server revocation unavailable"); }
      throw failure("connection_changed");
    }
    try { store.set(origin, { token: body.token, label: body.label, account: body.account_id ?? null }); }
    catch (error) {
      // Without a sealed credential this computer is not signed in; the
      // server-side session that was just issued must not be left behind.
      record("credential_store", "failed", "keychain_unavailable");
      try {
        await fetch(`${origin}/v1/auth/client/revoke`, {
          method: "POST", headers: { authorization: `Bearer ${body.token}`, accept: "application/json" }, redirect: "manual",
        });
      } catch { /* the credential was never stored here */ }
      throw failure("keychain_unavailable", error);
    }
    record("credential_store", "ok");
    return { phase: "signed_in", origin, account: body.account_id ?? null, label: body.label };
  }

  return {
    state,
    begin(origin) {
      if (pending) {
        if (pending.origin === origin) return pending.promise;
        finish(failure("superseded"));
      }
      failures.delete(origin);
      const verifier = base64url(random(48));
      const challenge = base64url(crypto.createHash("sha256").update(verifier).digest());
      const expectedState = base64url(random(24));
      const flowId = {};
      let resolve, reject;
      const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
      const server = http.createServer(async (request, response) => {
        const url = new URL(request.url ?? "/", "http://127.0.0.1");
        if (request.method !== "GET" || url.pathname !== CALLBACK_PATH) {
          response.writeHead(404).end();
          return;
        }
        const reply = (status, title, detail) => {
          response.writeHead(status, {
            "content-type": "text/html; charset=utf-8", "cache-control": "no-store",
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'",
          });
          response.end(page(title, detail));
        };
        if (url.searchParams.get("state") !== expectedState) {
          record("callback", "failed", "state_mismatch");
          reply(400, "登录请求不匹配", "请回到 OC 客户端重新登录。");
          return;
        }
        const returned = url.searchParams.get("error");
        if (returned) {
          // The server ended the flow (refused, or the browser sign-in failed).
          const error = failure(RETURNED_ERRORS.has(returned) ? returned : "sign_in_failed");
          record("callback", "failed", error.code);
          reply(200, "这台电脑没有连接", `${error.message} 可以关闭此页面，回到 OC 客户端。`);
          finish(error, flowId);
          return;
        }
        if (!url.searchParams.get("code")) {
          record("callback", "failed", "code_missing");
          reply(400, "登录请求不匹配", "请回到 OC 客户端重新登录。");
          return;
        }
        record("callback", "ok");
        try {
          const result = await exchange(origin, url.searchParams.get("code"), verifier, flowId);
          reply(200, "这台电脑已连接 OC", "可以关闭此页面，OC 客户端会自动继续。");
          finish(result, flowId);
        } catch (error) {
          const failed = error.code ? error : failure("exchange_failed", error);
          reply(400, "登录未完成", failed.message);
          finish(failed, flowId);
        }
      });
      pending = { origin, server, promise, resolve, reject, timer: null, flowId, url: null };
      pending.timer = setTimeout(() => finish(failure("timeout"), flowId), timeoutMs);
      pending.timer.unref?.();
      server.listen(0, "127.0.0.1", () => {
        if (pending?.flowId !== flowId) { if (server.listening) server.close(); return; }
        const { port } = server.address();
        const redirect = `http://127.0.0.1:${port}${CALLBACK_PATH}`;
        const start = new URL("/v1/auth/client/start", origin);
        start.searchParams.set("redirect_uri", redirect);
        start.searchParams.set("state", expectedState);
        start.searchParams.set("code_challenge", challenge);
        start.searchParams.set("code_challenge_method", "S256");
        start.searchParams.set("device_label", label);
        pending.url = start.toString();
        record("begin", "ok");
        onChange(state(origin));
        Promise.resolve().then(() => openBrowser(pending.url)).then(
          () => record("browser_open", "ok"),
          (error) => { record("browser_open", "failed", "browser_unavailable"); finish(failure("browser_unavailable", error), flowId); },
        );
      });
      return promise;
    },
    /** Show the same pending approval again (the tab was closed); never a second flow. */
    async reopen(origin) {
      if (!pending || pending.origin !== origin || !pending.url) return state(origin);
      await openBrowser(pending.url);
      record("browser_open", "ok");
      return state(origin);
    },
    cancel(origin = pending?.origin ?? null) {
      if (pending && pending.origin === origin) finish(failure("cancelled"));
      return state(origin);
    },
    async signOut(origin) {
      if (pending?.origin === origin) finish(failure("cancelled"));
      failures.delete(origin);
      const saved = store.get(origin);
      store.delete(origin);
      onChange(state(origin));
      if (saved) {
        try {
          await fetch(`${origin}/v1/auth/client/revoke`, {
            method: "POST", headers: { authorization: `Bearer ${saved.token}`, accept: "application/json" },
            redirect: "manual", signal: AbortSignal.timeout(10_000),
          });
        } catch { /* The local session is removed even if the server is unreachable. */ }
      }
      const next = state(origin);
      return next;
    },
    forget(origin, expectedToken) {
      if (expectedToken !== undefined && store.get(origin)?.token !== expectedToken) return state(origin);
      store.delete(origin);
      const next = state(origin);
      onChange(next);
      return next;
    },
  };
}

module.exports = { CALLBACK_PATH, FAILURES, createDeviceAuth, deviceLabel };
