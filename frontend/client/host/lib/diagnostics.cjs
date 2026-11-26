"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { randomUUID } = require("node:crypto");
const { gzipSync } = require("node:zlib");
const { ACTIONS: RUNTIME_ACTIONS } = require("./policy.cjs");

const MAX_BYTES = 20 * 1024 * 1024;
const MAX_AGE = 7 * 24 * 60 * 60 * 1000;
const FILE_BYTES = 1024 * 1024;
const ID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
const TYPES = new Set(["lifecycle", "navigation", "action", "request", "push", "error", "host"]);
const EVENTS = new Set([
  "start", "quit", "window-open", "window-close", "navigate", "click", "command",
  "request", "request-failed", "resource-changed", "uncaught", "unhandled-rejection",
  "surface-error", "main-error", "connection", "auth", "runtime-start", "runtime-end",
  "runtime-failed", "renderer-gone", "mutation-failed", "query-failed", "cache-error", "scope-changed", "request-blocked",
  "push-invalid", "push-auth-check-failed", "push-connect-failed",
  "window-state-error",
  "command-failed",
  "native-notification", "native-shortcut", "native-update", "native-settings",
  "device-auth", "app-link", "hosting",
]);
// Hosting Agents on this computer: where it is and why it stopped. No path,
// project name, address or credential is ever part of these records.
const HOSTING_STAGES = new Set(["register", "agents", "start", "exit", "stop", "restart", "remove"]);
const HOSTING_CODES = new Set([
  "not_bundled", "not_connected", "registration_refused", "registration_failed", "component_failed",
  "start_failed", "keeps_stopping", "invalid_project", "invalid_request", "busy", "agent_probe_failed",
]);
// Where a device sign-in is, and why it ended. Codes are this client's own
// closed vocabulary; no server text, address, code, state or account is kept.
const AUTH_STAGES = new Set(["begin", "browser_open", "callback", "code_exchange", "credential_store", "finished"]);
const AUTH_CODES = new Set([
  "cancelled", "superseded", "timeout", "access_denied", "identity_not_linked", "sign_in_failed",
  "account_not_active", "exchange_failed", "connection_changed", "browser_unavailable",
  "keychain_unavailable", "state_mismatch", "code_missing",
]);
const LINK_ACTIONS = new Set(["open", "account", "connection", "connect", "connect-chosen", "rejected"]);
const IPC_CODES = new Set(["ipc_request_failed", "ipc_channel_closed", "ipc_request_blocked", "ipc_aborted"]);
const ACTIONS = new Set([
  "重新读取", "重新连接", "连接设置", "继续登录", "退出登录", "确认", "取消", "保存",
  "关闭", "返回", "前往", "展开侧栏", "收起侧栏", "项目目录", "诊断", "导出诊断日志",
  "清空日志", "刷新日志", "暂停", "恢复", "提交", "删除", "已读", "稍后提醒", "登录", "连接",
  "账户与套餐", "退出", "后退", "前进", "刷新",
  "标记已读", "确认完成", "两小时后提醒", "发送回答", "继续", "改方向", "停止", "确认停止", "发送方向",
  "批准", "拒绝", "预览", "应用", "上传", "导出", "创建", "归档", "知道了",
  "桌面设置", "检查更新", "下载更新", "重启并安装", "保存快捷键",
  "应用设置", "检查 OC 应用更新", "重启并更新", "现在检查", "断开", "换一台主机", "重新授权这台电脑",
  "停止这台电脑上的 OC", "启动这台电脑上的 OC", "复制连接信息", "准备卸载", "修改访问地址", "更换地址", "检查连接", "断开并选择",
  "查看计划", "批准这一版计划", "驳回这一版", "重试这一版更新", "批准保存", "拒绝保存",
  "批准进入实施", "驳回草案", "标记完成", "开启通知", "关闭此设备通知", "发送测试通知",
  "在此入口接收通知", "在手机入口接收通知", "确认导入", "返回工作",
]);
// Only literal protocol segments survive. Query strings and resource names never do.
const SEGMENTS = new Set(("v1 health live ready me server-info project projects work tasks task graph dag board records context ready "
  + "team tree roster resources message messages notifications dispositions read acknowledge snooze resolve inbox "
  + "account members permissions access sessions logout device-authorizations auth start callback "
  + "space files file text directory export import project-resources search intents intent actions "
  + "agent agents resident information operations system storage status connections infrastructure "
  + "runtime instructions reviews dispatch leases lease claim renew submit control answer "
  + "knowledge reconcile reconciliation plans plan bindings binding capabilities governance "
  + "distribution targets artifacts bootstrap changes setup actions add address answer append archive attention automation-run "
  + "automation-run-output automation-runs automations comments confirm decision definition definitions deliver delivery-result "
  + "dependencies draft draft-decision drafts event events intent list machines manifest mkdir move overview project-knowledge "
  + "promotion promotions provider providers receipts remove request restore run run-now schedule schedules seat seen self state "
  + "task-origin trash triage update upgrade-profiles upload write").split(/\s+/));

function safePath(value) {
  if (typeof value !== "string") return undefined;
  const pathname = value.split(/[?#]/, 1)[0].slice(0, 2048);
  if (!pathname.startsWith("/")) return undefined;
  return pathname.split("/").map((part) => !part || SEGMENTS.has(part) ? part : ":resource").join("/");
}

function safeRoute(value) {
  if (typeof value !== "string") return undefined;
  const pathname = value.split(/[?#]/, 1)[0];
  if (!["/", "/cockpit", "/connect", "/m"].includes(pathname)) return "/:page";
  const params = new URLSearchParams(value.split("?", 2)[1]?.split("#", 1)[0]);
  // These are product-owned view identifiers, not resource ids or search terms.
  const views = new Set(["today", "space", "work", "agent", "onboarding", "team", "messages", "projects", "system"]);
  const view = params.get("v");
  return `${pathname}${views.has(view) ? `?v=${view}` : ""}`;
}

function safeContent(type, value) {
  if (!value || typeof value !== "object" || Array.isArray(value) || !EVENTS.has(value.event)) {
    throw new TypeError("无效的诊断记录。");
  }
  const out = { event: value.event };
  if (RUNTIME_ACTIONS.has(value.command)) out.command = value.command;
  if (["ipc", "compatibility"].includes(value.stage)) out.stage = value.stage;
  if (value.event === "request-failed" && value.stage === "ipc" && IPC_CODES.has(value.code)) {
    out.code = value.code;
  }
  if (value.event === "device-auth") {
    if (AUTH_STAGES.has(value.stage)) out.stage = value.stage;
    if (["ok", "failed"].includes(value.result)) out.result = value.result;
    if (AUTH_CODES.has(value.code)) out.code = value.code;
  }
  if (value.event === "app-link" && LINK_ACTIONS.has(value.action)) out.action = value.action;
  if (value.event === "hosting") {
    if (HOSTING_STAGES.has(value.stage)) out.stage = value.stage;
    if (["ok", "failed", "begin"].includes(value.result)) out.result = value.result;
    if (HOSTING_CODES.has(value.code)) out.code = value.code;
  }
  for (const key of ["requestId"]) if (ID.test(value[key])) out[key] = value[key];
  for (const key of ["status", "durationMs", "ordinal", "sequence"]) {
    if (Number.isSafeInteger(value[key]) && value[key] >= 0) out[key] = value[key];
  }
  if (["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"].includes(value.method)) out.method = value.method;
  if (value.path) out.path = safePath(value.path);
  for (const key of ["from", "to"]) if (value[key]) out[key] = safeRoute(value[key]);
  if (ACTIONS.has(value.name)) out.name = value.name;
  if (["button", "link", "submit", "keyboard", "menu", "background", "toggle", "select", "disclosure"].includes(value.control)) out.control = value.control;
  if (["signed_out", "waiting", "signed_in", "unavailable"].includes(value.phase)) out.phase = value.phase;
  if (["connected", "disconnected", "unconfigured", "error", "idle", "connecting", "live", "degraded"].includes(value.state)) out.state = value.state;
  if (value.event === "native-update" && ["unsupported", "checking", "available", "current", "downloading", "downloaded"].includes(value.state)) out.state = value.state;
  if (["message", "agent", "work", "project", "space", "team", "account", "information", "resident", "automation", "system"].includes(value.resource)) out.resource = value.resource;
  if (["Error", "TypeError", "RangeError", "SyntaxError", "ReferenceError", "URIError", "AggregateError",
    "AbortError", "NetworkError", "SecurityError", "CockpitApiError"].includes(value.error)) out.error = value.error;
  if (type === "lifecycle") {
    if (typeof value.version === "string" && /^\d+\.\d+\.\d+(?:[-.][a-z0-9.]+)?$/i.test(value.version)) out.version = value.version;
    if (["win32", "darwin", "linux"].includes(value.system)) out.system = value.system;
  }
  if (type === "host" && value.event === "connection" && typeof value.server === "string") {
    try {
      const server = new URL(value.server);
      if (["http:", "https:"].includes(server.protocol)) out.server = server.origin;
    } catch { /* Invalid addresses are deliberately omitted, not logged verbatim. */ }
  }
  return out;
}

function createDiagnostics({ directory, now = Date.now, maxBytes = MAX_BYTES, fileBytes = FILE_BYTES, warn = console.warn }) {
  const sessionId = randomUUID();
  const settings = path.join(directory, "settings.json");
  let enabled = true;
  let failure = null;
  let warned = false;
  let index = 0;
  try {
    const saved = JSON.parse(fs.readFileSync(settings, "utf8"));
    if (typeof saved.enabled !== "boolean") throw new TypeError("invalid_settings");
    enabled = saved.enabled;
  } catch (error) {
    if (error.code !== "ENOENT") { enabled = false; report(); }
  }

  function report() {
    failure = "日志文件暂不可用，请检查客户端数据目录的空间和权限。";
    if (!warned) { warned = true; warn("OC diagnostics: local log storage unavailable"); }
  }
  function files() {
    return fs.readdirSync(directory).filter((name) => /^\d{13}-[a-f0-9-]+-\d+\.jsonl$/.test(name))
      .sort().map((name) => ({ file: path.join(directory, name), time: Number(name.slice(0, 13)) }));
  }
  function prune(incoming = 0) {
    const existing = files();
    let total = existing.reduce((sum, item) => sum + fs.statSync(item.file).size, 0);
    for (const item of existing) {
      const size = fs.statSync(item.file).size;
      if (item.time > now() - MAX_AGE && total + incoming <= maxBytes) continue;
      fs.unlinkSync(item.file);
      total -= size;
    }
  }
  function append(value) {
    try {
      if (!value || !TYPES.has(value.type)) throw new TypeError("无效的诊断类型。");
      if (value.operationId != null && !ID.test(value.operationId)) throw new TypeError("无效的操作号。");
      const content = safeContent(value.type, value.content);
      if (!enabled) return;
      const record = {
        time: new Date(now()).toISOString(), sessionId,
        operationId: value.operationId ?? null,
        type: value.type, content,
      };
      const line = `${JSON.stringify(record)}\n`;
      const size = Buffer.byteLength(line);
      if (size > fileBytes || size > maxBytes) throw new RangeError("诊断记录过大。");
      fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
      prune(size);
      let file = files().findLast((item) => item.file.includes(sessionId))?.file;
      if (!file || fs.statSync(file).size + size > fileBytes) file = path.join(directory, `${now()}-${sessionId}-${String(index++).padStart(6, "0")}.jsonl`);
      fs.appendFileSync(file, line, { mode: 0o600 });
      failure = null;
    } catch (error) {
      if (error instanceof TypeError || error instanceof RangeError) throw error;
      report();
    }
  }
  function records() {
    fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
    prune();
    return files().flatMap(({ file }) => fs.readFileSync(file, "utf8").trim().split("\n").filter(Boolean).map((line) => {
      const value = JSON.parse(line);
      // Re-sanitize disk content too: only the closed schema may leave the process.
      if (!ID.test(value.sessionId) || (value.operationId !== null && !ID.test(value.operationId)) || !TYPES.has(value.type)) throw new TypeError("invalid_log");
      if (typeof value.time !== "string" || !Number.isFinite(Date.parse(value.time))
          || new Date(value.time).toISOString() !== value.time) throw new TypeError("invalid_log_time");
      return { time: value.time, sessionId: value.sessionId, operationId: value.operationId, type: value.type, content: safeContent(value.type, value.content) };
    })).filter((record) => Date.parse(record.time) > now() - MAX_AGE);
  }
  return {
    sessionId,
    append,
    read(operationId = null) {
      if (operationId !== null && !ID.test(operationId)) throw new TypeError("无效的操作号。");
      try {
        const all = records();
        return { sessionId, enabled, error: failure, records: all.filter((record) => !operationId || record.operationId === operationId).slice(-500) };
      } catch { report(); return { sessionId, enabled, error: failure, records: [] }; }
    },
    setEnabled(value) {
      if (typeof value !== "boolean") throw new TypeError("无效的日志设置。");
      fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
      const temporary = `${settings}.tmp`;
      try {
        fs.writeFileSync(temporary, JSON.stringify({ enabled: value }), { mode: 0o600 });
        fs.renameSync(temporary, settings);
      } finally {
        if (fs.existsSync(temporary)) fs.unlinkSync(temporary);
      }
      enabled = value;
      failure = null;
      return this.read();
    },
    clear() {
      fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
      for (const { file } of files()) fs.unlinkSync(file);
      failure = null;
      return this.read();
    },
    export() {
      try { return gzipSync(records().map((record) => `${JSON.stringify(record)}\n`).join("")); }
      catch { report(); throw new Error(failure); }
    },
  };
}

function diagnosticOperationId(value) {
  if (value == null) return null;
  if (typeof value !== "string" || !ID.test(value)) throw new TypeError("无效的操作号。");
  return value;
}

module.exports = { createDiagnostics, diagnosticOperationId, safeContent, safePath, safeRoute };
