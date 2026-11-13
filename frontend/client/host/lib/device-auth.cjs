"use strict";

// Desktop sign-in against the connected OC server (RFC 8252 loopback + PKCE).
// The system browser signs in on the server, which redirects a one-time code
// to a single-use loopback listener; the code is exchanged for a per-device
// application session.  The official website is never contacted directly.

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

function createDeviceAuth({
  fetch, openBrowser, store, onChange = () => {}, random = crypto.randomBytes, label = deviceLabel(),
  timeoutMs = FLOW_TIMEOUT_MS,
}) {
  let pending = null;

  function state(origin) {
    if (pending && pending.origin === origin) return { phase: "waiting", origin };
    const saved = origin ? store.get(origin) : null;
    return saved ? { phase: "signed_in", origin, account: saved.account, label: saved.label }
      : { phase: "signed_out", origin: origin ?? null };
  }

  function finish(result, flowId = pending?.flowId) {
    if (!pending || pending.flowId !== flowId) return;
    const current = pending;
    pending = null;
    clearTimeout(current.timer);
    current.server.close();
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
      throw new Error(body.error === "account_not_active" ? "账户未启用，无法登录。" : "登录未完成，请重试。");
    }
    if (pending?.flowId !== flowId) {
      try {
        const revoked = await fetch(`${origin}/v1/auth/client/revoke`, {
          method: "POST", headers: { authorization: `Bearer ${body.token}`, accept: "application/json" }, redirect: "manual",
        });
        if (!revoked.ok) console.warn("OC cancelled sign-in: server revocation unconfirmed");
      } catch { console.warn("OC cancelled sign-in: server revocation unavailable"); }
      throw new Error("登录已取消或连接已改变。");
    }
    store.set(origin, { token: body.token, label: body.label, account: body.account_id ?? null });
    return { phase: "signed_in", origin, account: body.account_id ?? null, label: body.label };
  }

  return {
    state,
    begin(origin) {
      if (pending) {
        if (pending.origin === origin) return pending.promise;
        finish(new Error("已取消上一次登录。"));
      }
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
        if (url.searchParams.get("state") !== expectedState || !url.searchParams.get("code")) {
          reply(400, "登录请求不匹配", "请回到 OC 客户端重新登录。");
          return;
        }
        try {
          const result = await exchange(origin, url.searchParams.get("code"), verifier, flowId);
          reply(200, "已登录 OC", "可以关闭此页面，回到 OC 客户端继续。");
          finish(result, flowId);
        } catch (error) {
          reply(400, "登录未完成", error.message);
          finish(error, flowId);
        }
      });
      pending = { origin, server, promise, resolve, reject, timer: null, flowId };
      pending.timer = setTimeout(() => finish(new Error("登录已超时，请重试。"), flowId), timeoutMs);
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
        onChange(state(origin));
        Promise.resolve(openBrowser(start.toString())).catch((error) => finish(error, flowId));
      });
      return promise;
    },
    cancel(origin = pending?.origin ?? null) {
      if (pending && pending.origin === origin) finish(new Error("登录已取消。"));
      return state(origin);
    },
    async signOut(origin) {
      if (pending?.origin === origin) finish(new Error("登录已取消。"));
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

module.exports = { CALLBACK_PATH, createDeviceAuth, deviceLabel };
