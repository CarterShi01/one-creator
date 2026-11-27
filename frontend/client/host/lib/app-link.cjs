"use strict";

const { endpoint } = require("./policy.cjs");

/**
 * Public application links.  They may focus OC, open its connection screen or
 * account page, or pre-fill a connection to an OC origin — the person still
 * confirms the connection and signs this device in.  A link never changes the
 * current connection or grants anything by itself. Share links name a target
 * instance and snapshot for a separately authorized local import preview.
 */
function appLink(value) {
  if (typeof value !== "string" || value.length > 2304 || /[\s\\\x00-\x1f\x7f]/.test(value)) {
    throw new Error("无效的 OC 应用链接。");
  }
  const url = new URL(value);
  const plain = (url.pathname === "" || url.pathname === "/") && !url.username && !url.password
    && !url.port && !url.hash;
  if (url.protocol === "contextoctopus:" && plain && url.hostname === "import-share") {
    const keys = [...url.searchParams.keys()];
    const instanceId = url.searchParams.get("instance"), shareId = url.searchParams.get("share");
    if (keys.some((key) => !["origin", "instance", "share"].includes(key))
        || new Set(keys).size !== keys.length
        || !instanceId || !/^[A-Za-z0-9._~-]{1,128}$/.test(instanceId)
        || !shareId || !/^share_[A-Za-z0-9_-]{24}$/.test(shareId)) {
      throw new Error("分享导入链接必须只携带目标 OC、分享标识及可选地址。");
    }
    return {
      action: "import-share", instanceId, shareId,
      origin: url.searchParams.has("origin") ? endpoint(url.searchParams.get("origin")) : null,
    };
  }
  if (url.protocol === "contextoctopus:" && plain && url.hostname === "connect") {
    const keys = [...url.searchParams.keys()];
    if (keys.length !== 1 || keys[0] !== "origin") throw new Error("连接链接只能携带一个 OC 地址。");
    return { action: "connect", origin: endpoint(url.searchParams.get("origin")) };
  }
  if (url.protocol !== "contextoctopus:" || !["open", "account", "connection"].includes(url.hostname)
      || !plain || url.search) {
    throw new Error("应用链接只能打开 OC、账户或连接设置，不能更换主脑或授予权限。");
  }
  return { action: url.hostname };
}

module.exports = { appLink };
