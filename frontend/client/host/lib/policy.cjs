"use strict";

const path = require("node:path");
const { fileURLToPath } = require("node:url");
const ACTIONS = new Set([
  "status", "doctor", "create", "connect-view", "start", "stop", "disconnect-view",
  "owner-continue",
  "prepare-uninstall", "account-service",
]);
const INPUT_FIELDS = Object.freeze({
  status: new Set(), doctor: new Set(), create: new Set(["confirmed"]),
  "connect-view": new Set(["endpoint", "confirmed"]),
  start: new Set(), stop: new Set(), "disconnect-view": new Set(["confirmed"]),
  "owner-continue": new Set(["confirmed"]), "prepare-uninstall": new Set(["confirmed"]),
  "account-service": new Set(),
});
const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);

function endpoint(value) {
  if (typeof value !== "string" || value.length > 2048 || /[\s\\\x00-\x1f\x7f]/.test(value)) {
    throw new Error("请输入不含空格或凭据的 OC 地址。");
  }
  const url = new URL(value);
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/"
      || (url.protocol !== "https:" && !(url.protocol === "http:" && LOOPBACK.has(url.hostname)))) {
    throw new Error("远程 OC 必须使用 HTTPS；只有本机地址允许 HTTP。请勿在地址中携带路径、凭据或参数。");
  }
  return url.origin;
}

function externalUrl(value) {
  if (typeof value !== "string" || value.length > 8192 || /[\x00-\x20\x7f\\]/.test(value)) {
    throw new Error("无效的外部地址。");
  }
  const url = new URL(value);
  if (url.username || url.password
      || (url.protocol !== "https:" && !(url.protocol === "http:" && LOOPBACK.has(url.hostname)))) {
    throw new Error("只允许 HTTPS 或本机 HTTP 页面。");
  }
  return url.href;
}

function request(value) {
  if (!value || typeof value !== "object" || Array.isArray(value) || !ACTIONS.has(value.action)) {
    throw new Error("不支持的 OC 操作。");
  }
  const input = value.input ?? {};
  if (!input || typeof input !== "object" || Array.isArray(input)
      || Buffer.byteLength(JSON.stringify(input)) > 32768) {
    throw new Error("操作输入无效或过大。");
  }
  if ("stateRoot" in value || "stateRoot" in input || "command" in input || "executable" in input) {
    throw new Error("界面不能指定本机控制目录或可执行命令。");
  }
  if (Object.keys(input).some((key) => !INPUT_FIELDS[value.action].has(key))) {
    throw new Error("OC 操作包含不支持的输入字段。");
  }
  if (value.action === "connect-view") {
    endpoint(input.endpoint);
    if (Object.keys(input).some((key) => !["endpoint", "confirmed"].includes(key))) {
      throw new Error("连接界面只能选择 OC 地址，不能提交 Agent 或设备授权。");
    }
  }
  if (["create", "connect-view", "disconnect-view", "owner-continue", "prepare-uninstall"].includes(value.action)
      && input.confirmed !== true) {
    throw new Error("请先确认本次操作及授权范围。");
  }
  if (value.action === "prepare-uninstall" && Object.keys(input).some((key) => key !== "confirmed")) {
    throw new Error("卸载准备只能提交明确确认，不能改变操作范围。");
  }
  return { action: value.action, input };
}

function trustedSender(event, contents, documentUrl) {
  if (event.sender !== contents || event.senderFrame !== contents.mainFrame) return false;
  try {
    const actual = new URL(event.senderFrame.url);
    const expected = new URL(documentUrl);
    if (actual.protocol !== "file:" || expected.protocol !== "file:"
        || actual.search || actual.hash || expected.search || expected.hash) return false;
    const actualPath = path.normalize(fileURLToPath(actual));
    const expectedPath = path.normalize(fileURLToPath(expected));
    return process.platform === "win32"
      ? actualPath.toLowerCase() === expectedPath.toLowerCase()
      : actualPath === expectedPath;
  } catch { return false; }
}

/** Only the bundled interface's main frame (``oc-app://workspace``) gets product IPC. */
function trustedAppSender(event, contents, origin = "oc-app://workspace") {
  if (event.sender !== contents || event.senderFrame !== contents.mainFrame) return false;
  try {
    const actual = new URL(event.senderFrame.url);
    return `${actual.protocol}//${actual.host}` === origin && !actual.username && !actual.password;
  } catch { return false; }
}

/** API contracts of the OC server this client release can operate. */
const SUPPORTED_API_CONTRACTS = new Set([1]);

function serverCompatibility(info) {
  if (!info || typeof info !== "object" || info.schema !== "oc.server-info/1") {
    return { compatible: false, reason: "unknown_server" };
  }
  if (!SUPPORTED_API_CONTRACTS.has(info.api_contract)) {
    return { compatible: false, reason: "unsupported_api_contract", apiContract: info.api_contract ?? null };
  }
  return { compatible: true, productVersion: info.product_version ?? null };
}

/**
 * macOS reaches /tmp, /var and /etc through links into /private, and the
 * runtime refuses a state directory whose path traverses a link. Name the
 * real location for exactly those system aliases; any other link is still
 * the runtime's to refuse.
 */
function macSystemPath(value, platform = process.platform) {
  if (platform !== "darwin") return value;
  return /^\/(tmp|var|etc)(\/|$)/.test(value) ? `/private${value}` : value;
}

function productState(argv, home) {
  const delimiter = argv.indexOf("--");
  const options = (delimiter < 0 ? argv : argv.slice(0, delimiter))
    .filter((argument) => argument.startsWith("--oc-state-root="));
  if (options.length > 1) throw new Error("只能指定一个 OC 数据目录。");
  if (!options.length) return { root: path.join(home, ".oc", "product"), custom: false };
  const value = options[0].slice("--oc-state-root=".length);
  if (!path.isAbsolute(value) || value.trim() !== value) throw new Error("OC 数据目录必须是明确的绝对路径。");
  const root = path.resolve(value);
  const same = (left, right) => process.platform === "win32" ? left.toLowerCase() === right.toLowerCase() : left === right;
  if (same(root, path.parse(root).root) || same(root, path.resolve(home))) {
    throw new Error("不能把文件系统根目录或整个用户目录作为 OC 数据目录。");
  }
  return { root: macSystemPath(root), custom: true };
}

module.exports = {
  ACTIONS, SUPPORTED_API_CONTRACTS, endpoint, externalUrl, request, serverCompatibility,
  trustedAppSender, trustedSender, productState, macSystemPath,
};
