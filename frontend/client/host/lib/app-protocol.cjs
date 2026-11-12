"use strict";

// The OC interface is bundled in the installer and served to the window from a
// privileged custom protocol.  The client never loads pages or scripts from a
// server: servers only answer data requests through the main-process API proxy.

const path = require("node:path");

const APP_SCHEME = "oc-app";
const APP_HOST = "workspace";
const APP_ORIGIN = `${APP_SCHEME}://${APP_HOST}`;

const CONTENT_TYPES = new Map([
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".mjs", "text/javascript; charset=utf-8"],
  [".css", "text/css; charset=utf-8"],
  [".json", "application/json; charset=utf-8"],
  [".svg", "image/svg+xml"],
  [".png", "image/png"],
  [".ico", "image/x-icon"],
  [".woff", "font/woff"],
  [".woff2", "font/woff2"],
  [".ttf", "font/ttf"],
  [".map", "application/json; charset=utf-8"],
  [".txt", "text/plain; charset=utf-8"],
  [".webmanifest", "application/manifest+json"],
]);

const CONTENT_SECURITY_POLICY = [
  "default-src 'self'", "base-uri 'self'", "object-src 'none'", "frame-ancestors 'none'",
  "connect-src 'self'", "img-src 'self' data:", "font-src 'self'", "style-src 'self' 'unsafe-inline'",
  "script-src 'self'", "worker-src 'self'", "form-action 'none'", "frame-src https:",
].join("; ");

/** Node serializes a non-special custom scheme's ``URL.origin`` as ``null``.
 * Compare the privileged scheme and host explicitly instead of treating a
 * bundled client route as an external link.
 */
function isAppUrl(value) {
  try {
    const url = value instanceof URL ? value : new URL(value);
    return `${url.protocol}//${url.host}` === APP_ORIGIN
      && !url.username && !url.password;
  } catch { return false; }
}

/**
 * Map an ``oc-app://workspace/...`` URL to a file inside the bundled interface.
 * Unknown extension-less paths are client routes and resolve to index.html.
 */
function resolveAppFile(root, rawUrl, exists) {
  let url;
  try { url = new URL(rawUrl); } catch { return { status: 400 }; }
  if (url.protocol !== `${APP_SCHEME}:` || url.host !== APP_HOST) return { status: 404 };
  let decoded;
  try { decoded = decodeURIComponent(url.pathname); } catch { return { status: 400 }; }
  if (decoded.includes("\0") || decoded.includes("\\")) return { status: 400 };
  const segments = decoded.split("/").filter(Boolean);
  if (segments.some((segment) => segment === ".." || segment === "." || segment.startsWith("."))) {
    return { status: 404 };
  }
  const base = path.resolve(root);
  const candidate = path.resolve(base, ...segments);
  if (candidate !== base && !candidate.startsWith(base + path.sep)) return { status: 404 };
  const extension = path.extname(candidate).toLowerCase();
  if (segments.length && extension && exists(candidate)) {
    return { status: 200, file: candidate, contentType: CONTENT_TYPES.get(extension) ?? "application/octet-stream" };
  }
  if (segments.length && extension) return { status: 404 };
  const index = path.join(base, "index.html");
  return exists(index)
    ? { status: 200, file: index, contentType: CONTENT_TYPES.get(".html") }
    : { status: 503 };
}

module.exports = {
  APP_HOST, APP_ORIGIN, APP_SCHEME, CONTENT_SECURITY_POLICY, isAppUrl, resolveAppFile,
};
