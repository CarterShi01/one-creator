"use strict";

// Per-server desktop application sessions, encrypted with the operating
// system keychain (Electron safeStorage) before they touch the disk.

const fs = require("node:fs");
const path = require("node:path");

function createCredentialStore({ file, encrypt, decrypt, available = () => true }) {
  function read() {
    try {
      const raw = fs.readFileSync(file, "utf8");
      const document = JSON.parse(raw);
      return document && typeof document === "object" && document.schema === "oc.desktop-sessions/1"
        && document.sessions && typeof document.sessions === "object" ? document.sessions : {};
    } catch { return {}; }
  }

  function write(sessions) {
    fs.mkdirSync(path.dirname(file), { recursive: true, mode: 0o700 });
    const temporary = `${file}.${process.pid}.tmp`;
    fs.writeFileSync(temporary, JSON.stringify({ schema: "oc.desktop-sessions/1", sessions }), { mode: 0o600 });
    fs.renameSync(temporary, file);
  }

  return {
    get(origin) {
      const entry = read()[origin];
      if (!entry || typeof entry.sealed !== "string") return null;
      try {
        const token = decrypt(Buffer.from(entry.sealed, "base64"));
        return { origin, token, label: entry.label ?? null, account: entry.account ?? null };
      } catch { return null; }
    },
    set(origin, { token, label, account }) {
      if (!available()) throw new Error("系统钥匙串不可用，无法安全保存登录状态。");
      if (typeof token !== "string" || !token) throw new Error("登录凭证无效。");
      const sessions = read();
      sessions[origin] = {
        sealed: Buffer.from(encrypt(token)).toString("base64"),
        label: label ?? null, account: account ?? null, saved_at: new Date().toISOString(),
      };
      write(sessions);
    },
    delete(origin) {
      const sessions = read();
      if (!(origin in sessions)) return false;
      delete sessions[origin];
      write(sessions);
      return true;
    },
  };
}

module.exports = { createCredentialStore };
