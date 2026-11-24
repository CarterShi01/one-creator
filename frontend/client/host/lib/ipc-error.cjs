"use strict";

/** Electron prefixes rejected IPC calls with the private channel name. */
function userFacingIpcError(value) {
  const raw = value instanceof Error ? value.message : String(value ?? "");
  const message = raw
    .replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, "")
    .trim();
  return new Error(message || "操作没有完成，请重试。");
}

module.exports = { userFacingIpcError };
