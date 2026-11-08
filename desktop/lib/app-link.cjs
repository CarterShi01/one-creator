"use strict";

function appLink(value) {
  if (typeof value !== "string" || value.length > 256 || /[\s\\\x00-\x1f\x7f]/.test(value)) {
    throw new Error("无效的 OC 应用链接。");
  }
  const url = new URL(value);
  if (url.protocol !== "contextoctopus:" || !["open", "account", "connection"].includes(url.hostname)
      || (url.pathname !== "" && url.pathname !== "/")
      || url.username || url.password || url.port || url.search || url.hash) {
    throw new Error("应用链接只能打开 OC、账户或连接设置，不能更换主脑或授予权限。");
  }
  return url.hostname;
}

module.exports = { appLink };
