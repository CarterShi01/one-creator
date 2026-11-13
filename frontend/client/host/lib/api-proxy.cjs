"use strict";

// Data requests from the bundled interface to the connected OC server.  The
// main process attaches the device credential, so the credential never enters
// page JavaScript, and only the human ``/v1`` API of the selected server can be
// reached.

const METHODS = new Set(["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"]);
const REQUEST_HEADERS = new Set(["accept", "content-type", "if-none-match", "if-match", "x-request-id"]);
const RESPONSE_HEADERS = ["content-type", "etag", "cache-control", "retry-after", "last-modified", "x-request-id"];
const MAX_BODY = 8 * 1024 * 1024;
const MAX_RESPONSE = 32 * 1024 * 1024;
// Whole-space import and export move one archive: larger bounds, longer time.
const SPACE_PREFIX = "/v1/space/";
const SPACE_MAX_BODY = 96 * 1024 * 1024;
const SPACE_MAX_RESPONSE = 512 * 1024 * 1024;
const SPACE_TIMEOUT_MS = 10 * 60 * 1000;
const isSpace = (path) => String(path).startsWith(SPACE_PREFIX);
const DEFAULT_TIMEOUT_MS = 60_000;

function containsCredential(value, token) {
  if (typeof token !== "string" || token.length < 16) return false;
  return Buffer.isBuffer(value) ? value.includes(Buffer.from(token)) : String(value).includes(token);
}

function apiRequest(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("无效的数据请求。");
  const { path, method = "GET", headers = {}, body, operationId } = value;
  if (operationId != null && !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(operationId)) {
    throw new Error("操作号无效。");
  }
  if (typeof path !== "string" || path.length > 4096 || !path.startsWith("/v1/")
      || /[\s\\\x00-\x1f\x7f#]/.test(path)) {
    throw new Error("只允许访问 OC 服务端的 /v1 数据接口。");
  }
  const pathname = path.split("?", 1)[0];
  let decoded;
  try { decoded = decodeURIComponent(pathname); } catch { throw new Error("数据请求路径无效。"); }
  if (decoded.startsWith("/v1/auth/")) throw new Error("登录凭据只能由主进程处理。");
  if (decoded === "/v1/changes") throw new Error("实时连接只能由主进程持有。");
  if (decoded.split("/").some((segment) => segment === ".." || segment === ".")) {
    throw new Error("数据请求路径无效。");
  }
  const verb = String(method).toUpperCase();
  if (!METHODS.has(verb)) throw new Error("不支持的请求方法。");
  if (!headers || typeof headers !== "object" || Array.isArray(headers)) throw new Error("请求头无效。");
  const safeHeaders = {};
  for (const [name, raw] of Object.entries(headers)) {
    const key = name.toLowerCase();
    if (!REQUEST_HEADERS.has(key)) continue;
    if (typeof raw !== "string" || raw.length > 1024 || /[\r\n]/.test(raw)) throw new Error("请求头无效。");
    if (key === "x-request-id" && !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(raw)) throw new Error("请求号无效。");
    safeHeaders[key] = raw;
  }
  if (body !== undefined && body !== null) {
    if (typeof body !== "string") throw new Error("请求体必须是文本。");
    if (Buffer.byteLength(body) > (isSpace(path) ? SPACE_MAX_BODY : MAX_BODY)) throw new Error("请求体过大。");
    if (verb === "GET" || verb === "HEAD") throw new Error("GET 请求不能携带请求体。");
  }
  return { path, method: verb, headers: safeHeaders, body: body ?? undefined, ...(operationId !== undefined ? { operationId } : {}) };
}

/** Read a response body as bytes, or null once it exceeds `limit` bytes. */
async function readCapped(response, limit) {
  if (!response.body || typeof response.body.getReader !== "function") {
    const bytes = Buffer.from(await response.arrayBuffer());
    return bytes.length > limit ? null : bytes;
  }
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > limit) {
      await reader.cancel().catch(() => {});
      return null;
    }
    chunks.push(Buffer.from(value));
  }
  return Buffer.concat(chunks);
}

/** Text bodies cross IPC as UTF-8; anything else (a zip export) as base64. */
function isTextType(contentType) {
  const type = String(contentType ?? "").split(";", 1)[0].trim().toLowerCase();
  return !type || type.startsWith("text/") || type === "application/json" || type.endsWith("+json")
    || type === "application/xml" || type.endsWith("+xml") || type === "application/javascript";
}

function createApiProxy({ fetch, getConnection, onUnauthorized = () => {}, timeoutMs = DEFAULT_TIMEOUT_MS }) {
  return async function request(value) {
    const validated = apiRequest(value);
    const connection = await getConnection();
    if (!connection || !connection.origin) {
      return { status: 503, headers: { "content-type": "application/json" }, body: JSON.stringify({ error: "not_connected" }) };
    }
    const headers = { accept: "application/json", ...validated.headers };
    if (connection.token) headers.authorization = `Bearer ${connection.token}`;
    const controller = new AbortController();
    // The timeout covers the whole exchange, including reading the body.
    const timer = setTimeout(() => controller.abort(), isSpace(validated.path) ? Math.max(timeoutMs, SPACE_TIMEOUT_MS) : timeoutMs);
    let response;
    let bytes;
    try {
      response = await fetch(`${connection.origin}${validated.path}`, {
        method: validated.method, headers, body: validated.body, redirect: "manual", credentials: "omit", signal: controller.signal,
      });
      // Redirects are never followed: the credential must not travel elsewhere.
      if (response.status >= 300 && response.status < 400) {
        return { status: 502, headers: { "content-type": "application/json" }, body: JSON.stringify({ error: "unexpected_redirect" }) };
      }
      bytes = await readCapped(response, isSpace(validated.path) ? SPACE_MAX_RESPONSE : MAX_RESPONSE);
      if (bytes === null) {
        controller.abort();
        return { status: 502, headers: { "content-type": "application/json" }, body: JSON.stringify({ error: "response_too_large" }) };
      }
    } catch (error) {
      return {
        status: 0, headers: {},
        body: JSON.stringify({ error: "network", detail: error?.name === "AbortError" ? "timeout" : "unreachable" }),
      };
    } finally { clearTimeout(timer); }
    if (response.status === 401 && connection.token) await onUnauthorized(connection.origin);
    if (containsCredential(bytes, connection.token)
        || [...response.headers.values()].some((value) => containsCredential(value, connection.token))) {
      return {
        status: 502, headers: { "content-type": "application/json", "x-oc-local-error": "credential_response_blocked" },
        body: JSON.stringify({ error: "credential_response_blocked" }),
      };
    }
    const out = {};
    for (const name of RESPONSE_HEADERS) {
      const header = response.headers.get(name);
      if (header) out[name] = header;
    }
    if (!isTextType(out["content-type"])) {
      return { status: response.status, headers: out, body: bytes.toString("base64"), bodyEncoding: "base64" };
    }
    return { status: response.status, headers: out, body: bytes.toString("utf8") };
  };
}

module.exports = { apiRequest, createApiProxy, isTextType, containsCredential };
