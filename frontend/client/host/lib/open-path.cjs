"use strict";

// "Open in file manager" for the space folder.  Only a server on this machine
// keeps the space on this machine's disk, so the path is accepted only while the
// connected origin is a loopback address; the path must be absolute and plain.

const path = require("node:path");

const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);
const MAX_PATH = 4096;

function isLocalOrigin(origin) {
  if (typeof origin !== "string" || !origin) return false;
  try { return LOOPBACK.has(new URL(origin).hostname); } catch { return false; }
}

/** The validated absolute path to open, or an Error explaining the refusal. */
function openPathRequest(value, origin, platform = process.platform) {
  if (!isLocalOrigin(origin)) throw new Error("只有连接本机 OC 时才能在文件管理器中打开空间。");
  if (typeof value !== "string" || !value || value.length > MAX_PATH || /[\x00-\x1f\x7f]/.test(value)) {
    throw new Error("无效的本机路径。");
  }
  const flavour = platform === "win32" ? path.win32 : path.posix;
  if (!flavour.isAbsolute(value)) throw new Error("只能打开绝对路径。");
  const normalized = flavour.normalize(value);
  if (normalized.split(/[\\/]/).includes("..")) throw new Error("无效的本机路径。");
  return normalized;
}

module.exports = { isLocalOrigin, openPathRequest };
