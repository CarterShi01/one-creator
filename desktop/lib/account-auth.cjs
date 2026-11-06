"use strict";

const http = require("node:http");
const { createHash, randomBytes, timingSafeEqual } = require("node:crypto");

const COOKIE = "oc_home_session";
const CALLBACK = "/oc-account/callback";
const opaque = (value) => typeof value === "string" && /^[A-Za-z0-9_-]{43,128}$/.test(value);

/**
 * Main-process only. The caller supplies its approved official origin, shared
 * Electron Session, and system-browser opener. All four async methods return
 * only {phase, account: null | {id,email,display_name}, error: null | publicCode}.
 * begin() never waits for browser approval; poll getState() for completion.
 */
function createAccountAuth({ officialOrigin, session, openBrowser, fetcher = fetch, timeoutMs = 600000 }) {
  let official;
  try { official = new URL(officialOrigin); }
  catch { throw new Error("Invalid official account origin"); }
  if ((official.protocol !== "https:" && !(official.protocol === "http:" && official.hostname === "127.0.0.1"))
      || official.username || official.password || official.pathname !== "/" || official.search || official.hash) {
    throw new Error("Invalid official account origin");
  }
  const origin = official.origin;
  if (!session?.cookies || typeof openBrowser !== "function"
      || !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 600000) {
    throw new Error("Invalid account sign-in configuration");
  }
  let state = { phase: "signed_out", account: null, error: null };
  let attempt = null;
  let generation = 0;
  let cookieWrite = Promise.resolve();
  const withCookieLock = (operation) => {
    const result = cookieWrite.then(operation);
    cookieWrite = result.catch(() => {});
    return result;
  };
  const snapshot = () => structuredClone(state);
  const accountOf = (value) => {
    if (!value || typeof value.id !== "string" || value.id.length > 96
        || typeof value.email !== "string" || value.email.length > 320
        || typeof value.display_name !== "string" || value.display_name.length > 80) {
      throw new Error("Invalid account response");
    }
    return { id: value.id, email: value.email, display_name: value.display_name };
  };
  const cookieToken = async () => {
    const cookies = await session.cookies.get({ url: `${origin}/`, name: COOKIE });
    const cookie = cookies.find((item) => item.name === COOKIE && item.httpOnly
      && item.hostOnly !== false && item.path === "/"
      && (official.protocol !== "https:" || item.secure));
    return cookie?.value ?? null;
  };
  const request = async (path, body, token, signal) => {
    const response = await fetcher(`${origin}${path}`, {
      method: body === undefined ? "GET" : "POST", redirect: "manual",
      headers: { accept: "application/json", ...(body === undefined ? {} : { "content-type": "application/json" }),
        ...(token ? { cookie: `${COOKIE}=${token}` } : {}) },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(15000)]) : AbortSignal.timeout(15000),
    });
    if (Number(response.headers.get("content-length")) > 16384) throw new Error("Invalid account response");
    const reader = response.body?.getReader();
    const chunks = [];
    if (reader) {
      let size = 0;
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > 16384) throw new Error("Invalid account response");
          chunks.push(Buffer.from(value));
        }
      } finally { await reader.cancel(); }
    }
    const value = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    if (!response.ok) {
      const error = new Error("Account request failed");
      error.status = response.status;
      throw error;
    }
    return { value, headers: response.headers };
  };
  const close = (current) => {
    clearTimeout(current.timer);
    current.server?.close();
    current.server?.closeIdleConnections();
  };
  const cancelGrant = async (current) => {
    if (current.id && current.cancelToken) {
      await request("/api/native-auth/cancel", { request_id: current.id, cancel_token: current.cancelToken });
    }
  };
  const restoreCookie = async (current) => {
    if (!current.cookieTouched) return;
    if (current.originalCookie && !current.discardCookie) {
      const { name, value, path, httpOnly, secure, sameSite, expirationDate } = current.originalCookie;
      await session.cookies.set({ url: `${origin}/`, name, value, path, httpOnly, secure, sameSite,
        ...(expirationDate ? { expirationDate } : {}) });
    } else await session.cookies.remove(`${origin}/`, COOKIE);
    await session.cookies.flushStore();
  };
  const fail = async (current, error) => {
    if (attempt !== current) return;
    attempt = null;
    current.controller.abort();
    close(current);
    state = { phase: "error", account: state.account, error };
    try { await cancelGrant(current); } catch { /* The unapproved request expires on the authority. */ }
  };
  const restore = async () => {
    if (attempt) return snapshot();
    const version = generation;
    try {
      const token = await cookieToken();
      if (!token) {
        if (version === generation) state = { phase: "signed_out", account: null, error: null };
      } else {
        const { value } = await request("/api/home", undefined, token);
        const account = accountOf(value.account);
        if (version === generation) state = { phase: "signed_in", account, error: null };
      }
    } catch (error) {
      if (version === generation) state = error?.status === 401
        ? { phase: "signed_out", account: null, error: null }
        : { phase: "error", account: null, error: "account_unavailable" };
    }
    return snapshot();
  };
  const start = async (current) => {
    try {
      const server = http.createServer(async (req, res) => {
        res.setHeader("cache-control", "no-store");
        res.setHeader("referrer-policy", "no-referrer");
        res.setHeader("content-type", "text/plain; charset=utf-8");
        res.setHeader("connection", "close");
        res.setHeader("content-security-policy", "default-src 'none'; frame-ancestors 'none'");
        const reply = (status, text) => { res.writeHead(status); res.end(text); };
        if (req.method !== "GET" || req.headers.host !== current.host || req.headers.origin) {
          return reply(400, "Invalid sign-in callback.");
        }
        let callback;
        try { callback = new URL(req.url, current.redirectUri); } catch { return reply(400, "Invalid sign-in callback."); }
        if (req.url.split("?")[0] !== CALLBACK || callback.pathname !== CALLBACK || callback.hash || callback.searchParams.size !== 2
            || callback.searchParams.getAll("state").length !== 1 || callback.searchParams.getAll("code").length !== 1) {
          return reply(400, "Invalid sign-in callback.");
        }
        const returnedState = callback.searchParams.get("state");
        const code = callback.searchParams.get("code");
        if (!opaque(returnedState) || returnedState.length !== current.state.length
            || !timingSafeEqual(Buffer.from(returnedState), Buffer.from(current.state))
            || !opaque(code) || current.exchanging || attempt !== current) {
          return reply(400, "Invalid or expired sign-in callback.");
        }
        current.exchanging = true;
        try {
          const { value, headers } = await request("/api/native-auth/exchange", {
            code, state: current.state, code_verifier: current.verifier, redirect_uri: current.redirectUri,
          }, null, current.controller.signal);
          const account = accountOf(value.account);
          const issued = headers.get("set-cookie");
          const parts = issued?.split(";").map((part) => part.trim());
          const token = parts?.[0]?.match(/^oc_home_session=(home1\.[A-Za-z0-9_-]{43})$/)?.[1];
          const ttl = Number(parts?.find((part) => /^Max-Age=/i.test(part))?.split("=")[1]);
          if (!token || !parts.includes("HttpOnly") || !parts.includes("Path=/")
              || !parts.includes("SameSite=Strict") || parts.some((part) => /^Domain=/i.test(part))
              || (official.protocol === "https:" && !parts.includes("Secure"))
              || !Number.isSafeInteger(ttl) || ttl < 60 || ttl > 31 * 86400) {
            throw new Error("Invalid session cookie");
          }
          await withCookieLock(async () => {
            if (attempt !== current) throw new Error("Sign-in cancelled");
            try {
              current.originalCookie = (await session.cookies.get({ url: `${origin}/`, name: COOKIE }))
                .find((item) => item.name === COOKIE);
              current.cookieTouched = true;
              await session.cookies.set({
                url: `${origin}/`, name: COOKIE, value: token, path: "/", httpOnly: true,
                secure: official.protocol === "https:", sameSite: "strict", expirationDate: Date.now() / 1000 + ttl,
              });
              await session.cookies.flushStore();
              if (attempt !== current) throw new Error("Sign-in cancelled");
              attempt = null;
              state = { phase: "signed_in", account, error: null };
            } catch (error) {
              await restoreCookie(current);
              throw error;
            }
          });
          reply(200, "Signed in to OC. Return to the application; you can close this tab.");
          close(current);
        } catch {
          reply(400, "Sign-in could not be completed. Return to OC and retry.");
          await fail(current, "sign_in_failed");
        }
      });
      current.server = server;
      server.requestTimeout = 15000;
      server.headersTimeout = 10000;
      await new Promise((resolve, reject) => {
        server.once("error", reject);
        server.listen(0, "127.0.0.1", resolve);
      });
      server.on("error", () => { void fail(current, "sign_in_failed"); });
      if (attempt !== current) return close(current);
      current.host = `127.0.0.1:${server.address().port}`;
      current.redirectUri = `http://${current.host}${CALLBACK}`;
      const { value } = await request("/api/native-auth/start", {
        state: current.state, redirect_uri: current.redirectUri,
        code_challenge_method: "S256",
        code_challenge: createHash("sha256").update(current.verifier).digest("base64url"),
      }, null, current.controller.signal);
      if (!opaque(value.request_id) || !opaque(value.cancel_token)
          || value.authorization_path !== `/desktop-auth?request=${encodeURIComponent(value.request_id)}`
          || !Number.isFinite(Date.parse(value.expires_at))) throw new Error("Invalid authorization request");
      current.id = value.request_id;
      current.cancelToken = value.cancel_token;
      if (attempt !== current) { await cancelGrant(current); return; }
      const browser = new URL(value.authorization_path, origin);
      if (browser.origin !== origin || browser.username || browser.password || browser.hash) throw new Error("Unsafe browser URL");
      await openBrowser(browser.toString());
    } catch { await fail(current, "sign_in_failed"); }
  };
  return {
    async begin() {
      if (attempt) return snapshot();
      generation++;
      const current = {
        state: randomBytes(32).toString("base64url"),
        verifier: randomBytes(48).toString("base64url"),
        controller: new AbortController(),
      };
      attempt = current;
      state = { phase: "waiting", account: state.account, error: null };
      current.timer = setTimeout(() => { void fail(current, "sign_in_expired"); }, timeoutMs);
      current.timer.unref?.();
      void start(current);
      return snapshot();
    },
    async getState() { return attempt || state.phase === "error" ? snapshot() : restore(); },
    async cancel() {
      const current = attempt;
      generation++;
      attempt = null;
      if (current) {
        current.controller.abort();
        close(current);
        try { await cancelGrant(current); }
        catch { state = { phase: "error", account: state.account, error: "cancel_unconfirmed" }; return snapshot(); }
        await cookieWrite;
      }
      return restore();
    },
    async logout() {
      const current = attempt;
      generation++;
      attempt = null;
      try {
        if (current) { current.discardCookie = true; current.controller.abort(); close(current); await cancelGrant(current); }
        const token = await cookieToken();
        if (token) await request("/api/native-auth/logout", {}, token);
        await withCookieLock(async () => {
          await session.cookies.remove(`${origin}/`, COOKIE);
          await session.cookies.flushStore();
        });
        state = { phase: "signed_out", account: null, error: null };
      } catch {
        state = { phase: "error", account: state.account, error: "logout_failed" };
      }
      return snapshot();
    },
  };
}

module.exports = { createAccountAuth };
