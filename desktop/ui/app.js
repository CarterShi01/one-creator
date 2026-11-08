"use strict";
const $ = (id) => document.getElementById(id);
document.body.dataset.platform = window.oc.platform;
let busy = false;
let verificationUrl = null;
let guideUrl = null;
let localInstallReady = false;
let accountBusy = false;
let accountTimer;
let accountPhase = "signed_out";
let configurationReady = false;
const accountErrors = {
  account_unavailable: "官方账户服务暂不可用。私有 OC 不受影响。",
  sign_in_failed: "登录未完成，请重新发起；连接与 Agent 权限未改变。",
  sign_in_expired: "本次登录已过期，请重新发起。",
  cancel_unconfirmed: "取消尚未得到官方确认，请勿把它当作已登录。",
  logout_failed: "退出尚未确认，请检查网络后重试。",
};
const phaseNames = {
  unconfigured: "尚未连接", ready: "可达", offline: "暂不可达", stopped: "已停止",
  "authorization-required": "待身份设置", error: "需要处理",
};
function feedback(message, error = false) {
  $("feedback").textContent = message;
  $("feedback").dataset.error = String(error);
}
function renderAccount(state) {
  const previous = accountPhase;
  accountPhase = state.phase;
  const waiting = state.phase === "waiting";
  const signedIn = state.phase === "signed_in";
  $("account-name").textContent = signedIn ? (state.account?.display_name || state.account?.email || "已登录 OC") : "你的 OC 账户";
  $("account-state").textContent = waiting ? "已打开系统浏览器；确认后自动返回。" : signedIn
    ? (state.account?.email || "账户已连接") : "按需登录；不会自动授予 Agent 权限。";
  $("account-open").textContent = signedIn ? "账户与方案" : "在浏览器中登录";
  $("account-open").disabled = accountBusy || waiting;
  $("account-cancel").hidden = !waiting;
  $("account-logout").hidden = !signedIn;
  $("account-feedback").textContent = typeof state.error === "string"
    ? accountErrors[state.error] || `账户操作未完成（${state.error}）。` : state.error?.message || "";
  $("account-feedback").dataset.error = String(state.phase === "error");
  clearTimeout(accountTimer);
  if (waiting) accountTimer = setTimeout(() => { void accountOperation("status"); }, 1200);
  if (previous === "waiting" && signedIn) void accountOperation("open");
}
async function accountOperation(action) {
  if (accountBusy) return;
  accountBusy = true;
  $("account-open").disabled = true;
  try {
    const state = await window.oc.account(action);
    accountBusy = false;
    renderAccount(state);
  } catch (error) {
    accountBusy = false;
    clearTimeout(accountTimer);
    $("account-feedback").textContent = error.message || "账户服务暂不可用；私有连接没有改变。";
    $("account-feedback").dataset.error = "true";
    $("account-open").disabled = false;
  }
}
function updateCreateControls() {
  $("indexing-config").hidden = !localInstallReady;
  $("indexing-config").disabled = !localInstallReady || Boolean($("config-file").value);
  $("create-submit").disabled = !localInstallReady || busy;
  $("create-consent").disabled = !localInstallReady || busy;
}
function render(result) {
  const state = result.state ?? result;
  const doctor = result.doctor ?? state.doctor;
  if (typeof doctor?.host_ready === "boolean") localInstallReady = doctor.host_ready;
  if (!("phase" in state)) { $("diagnostics").textContent = JSON.stringify(result, null, 2); return; }
  $("phase").textContent = phaseNames[state.phase] ?? "状态未确认";
  $("phase").dataset.phase = state.phase;
  $("connection-control").title = `最近检查：${new Date().toLocaleTimeString()}。可达性不代表 Agent 执行权限。`;
  $("role-label").textContent = state.mode === "create" ? "主 OC · 本机" : state.mode === "join" ? "连接态 OC" : "尚未选择 OC";
  $("connection-location").textContent = state.endpoint || "选择主 OC";
  $("connection-location").title = state.endpoint || "启动自己的 OC，或连接已有 OC。";
  const configured = Boolean(state.mode);
  configurationReady = configured;
  $("first-run").hidden = configured;
  $("configured").hidden = !configured;
  $("workspace-nav").disabled = !configured || busy;
  $("agent-nav").disabled = !configured || busy;
  $("connection-title").textContent = state.mode === "create" ? "这台电脑承载你的主 OC。"
    : state.mode === "join" ? "正在使用已有 OC。" : "启动自己的 OC，或连接已有 OC。";
  $("connection-detail").textContent = state.endpoint
    ? `${state.endpoint} · ${state.viewerOnly ? "仅连接界面；业务权限由浏览器登录决定，未配置本机 Agent。" : "主脑与 Agent 接入是不同职责。"}`
    : "只选择主脑在哪里。Agent 的接入由 Agent 按指引主动完成。";
  $("start").hidden = state.mode !== "create";
  $("stop").hidden = state.mode !== "create";
  $("uninstall-detail").textContent = state.execution?.owned || state.execution?.enabled
    ? "旧版桌面曾认领执行组件。准备卸载会验证并停止这些旧版认领组件；未知或非本应用拥有的组件与全部项目数据保持不变。"
    : "连接态只清理桌面选择；独立 Agent 接入组件由其自己的退出流程管理。主 OC 数据始终保留。";
  const ownerPending = state.mode === "create" && state.phase === "authorization-required";
  $("authorization-step").hidden = !ownerPending;
  verificationUrl = ownerPending ? state.authorization?.verificationUrl ?? result.verificationUrl ?? null : null;
  $("authorization-link").hidden = !verificationUrl;
  guideUrl = state.endpoint ? `${state.endpoint}/setup` : null;
  $("agent-prompt").textContent = guideUrl ? `请按照 ${guideUrl} 的接入指引，把当前 Agent 接入我的 OC。请先说明安装和后台执行范围，经我确认后执行；不要创建另一份主脑。` : "";
  $("copy-agent-prompt").disabled = !guideUrl || busy;
  $("open-agent-guide").disabled = !guideUrl || busy;
  $("diagnostics").textContent = JSON.stringify(result, null, 2);
}
async function operation(label, task) {
  if (busy) return null;
  busy = true;
  document.querySelectorAll("main button, main input").forEach((control) => { control.disabled = true; });
  feedback(`${label}…`);
  try {
    const result = await task();
    if (result) render(result);
    if (result?.doctor?.host_ready === false) {
      const failures = (result.doctor.checks ?? []).filter((check) => check.status === "fail")
        .map((check) => `${check.summary}${check.remediation ? `\n${check.remediation}` : ""}`);
      feedback(`${label}：尚不满足主脑运行条件。\n${failures.join("\n") || (result.doctor.failures ?? []).join("、")}`, true);
    } else feedback(`${label}：已收到结果，请以当前状态为准。`);
    return result;
  } catch (error) {
    let message = error.message || "操作失败，结果尚未确认。";
    try { render(await invoke("status")); } catch (stateError) { message += `\n状态复核未成功：${stateError.message}`; }
    if ($("phase").textContent === "正在检查") { $("phase").textContent = "状态未读取"; $("phase").dataset.phase = "error"; }
    feedback(message, true);
    return null;
  } finally {
    busy = false;
    document.querySelectorAll("main button, main input").forEach((control) => { control.disabled = false; });
    updateCreateControls();
    $("workspace-nav").disabled = !configurationReady;
    $("agent-nav").disabled = !configurationReady;
  }
}
function invoke(action, input = {}) { return window.oc.invoke(action, input); }
async function showConnection() {
  try { await window.oc.showConnection(); }
  catch (error) { feedback(error.message, true); }
}
function choose(kind) {
  $("create-form").hidden = kind !== "create";
  $("join-form").hidden = kind !== "join";
  $("choose-create").setAttribute("aria-pressed", String(kind === "create"));
  $("choose-join").setAttribute("aria-pressed", String(kind === "join"));
}
$("choose-create").onclick = () => {
  choose("create"); localInstallReady = false; updateCreateControls();
  void operation("检查主脑运行条件", () => invoke("doctor"));
};
$("choose-join").onclick = () => choose("join");
$("connection-control").onclick = showConnection;
$("application-menu").onclick = async () => {
  try { await window.oc.openMenu(); } catch (error) { feedback(error.message, true); }
};
$("connection-nav").onclick = showConnection;
$("agent-nav").onclick = async () => { await showConnection(); $("agent-instructions").scrollIntoView({ block: "start" }); };
$("workspace-nav").onclick = () => operation("打开 Workspace", () => window.oc.openWorkspace());
$("workspace").onclick = $("workspace-nav").onclick;
$("return-workspace").onclick = $("workspace-nav").onclick;
for (const action of ["back", "forward", "reload"]) {
  $(`view-${action}`).onclick = async () => {
    try { await window.oc.history(action); } catch (error) { feedback(error.message, true); }
  };
}
window.oc.onHistoryState((state) => {
  for (const action of ["back", "forward", "reload"]) $(`view-${action}`).disabled = !state[action];
});
$("refresh").onclick = () => operation("重新检查", () => invoke(!$("first-run").hidden && !$("create-form").hidden ? "doctor" : "status"));
$("doctor").onclick = () => operation("检查主脑运行条件", () => invoke("doctor"));
$("create-form").onsubmit = async (event) => {
  event.preventDefault();
  if (!localInstallReady) { feedback("请先检查主脑运行条件。", true); return; }
  const input = { confirmed: $("create-consent").checked };
  if ($("release-url").value.trim()) input.releaseUrl = $("release-url").value.trim();
  if ($("release-archive").value) input.releaseArchive = $("release-archive").value;
  if ($("config-file").value) input.configFile = $("config-file").value;
  else input.modelProvider = {
    provider: "openai-compatible", endpoint: $("index-endpoint").value.trim(), api_key: $("index-key").value,
    model: $("index-model").value.trim(), dimension: $("index-dimension").valueAsNumber,
  };
  if (!input.configFile && $("official-home").value.trim()) input.officialHome = $("official-home").value.trim();
  try { await operation("启动主 OC", () => invoke("create", input)); } finally { $("index-key").value = ""; }
};
$("join-form").onsubmit = async (event) => {
  event.preventDefault();
  const result = await operation("连接已有 OC", () => invoke("connect-view", { endpoint: $("endpoint").value.trim(), confirmed: $("join-consent").checked }));
  if ((result?.state ?? result)?.phase === "ready") await operation("打开 Workspace", () => window.oc.openWorkspace());
};
$("start").onclick = () => operation("启动主 OC", () => invoke("start"));
$("stop").onclick = () => {
  if (window.confirm("停止后，连接到这台主脑的设备将暂时不可达。项目不会删除，独立 Agent 组件不会停止。")) {
    void operation("停止主 OC", () => invoke("stop"));
  }
};
$("owner-continue").onclick = () => operation("继续首次身份设置", () => invoke("owner-continue", { confirmed: true }));
$("authorization-link").onclick = () => operation("打开主脑认领页", () => window.oc.openExternal(verificationUrl));
$("copy-agent-prompt").onclick = async () => {
  try { await navigator.clipboard.writeText($("agent-prompt").textContent); $("copy-feedback").textContent = "已复制。把它交给目标机器上的 Agent 执行。"; }
  catch { $("copy-feedback").textContent = "复制被阻止，请手动选择并复制上方指引。"; }
};
$("open-agent-guide").onclick = () => operation("打开接入指引", () => window.oc.openExternal(guideUrl));
$("disconnect").onclick = () => {
  if (window.confirm("断开当前 OC 界面？主脑数据与独立 Agent 接入组件将保留。")) {
    void operation("断开 OC", () => invoke("disconnect-view", { confirmed: true }));
  }
};
$("prepare-uninstall").onclick = async () => {
  const result = await operation("准备卸载", () => invoke("prepare-uninstall", { confirmed: $("uninstall-consent").checked }));
  if (result?.safeToUninstall) feedback("卸载准备完成，数据已保留。可以关闭 OC 并通过系统移除应用。");
};
$("account-open").onclick = () => accountOperation("open");
$("account-cancel").onclick = () => accountOperation("cancel");
$("account-logout").onclick = () => {
  if (window.confirm("退出官方账户？私有 OC、机器与 Agent 授权不受影响。")) void accountOperation("logout");
};
window.oc.onAccountState(renderAccount);
window.oc.onConnectionState(render);
window.oc.onSurfaceState((state) => {
  document.body.dataset.surface = state.surface;
  $("local-content").hidden = state.surface !== "connection";
  $("return-workspace").hidden = state.surface !== "account" || !configurationReady;
  $("connection-nav").setAttribute("aria-current", state.surface === "connection" ? "page" : "false");
  $("workspace-nav").setAttribute("aria-current", state.surface === "workspace" ? "page" : "false");
  if (state.error) feedback(state.error, true);
});
document.querySelectorAll("[data-file]").forEach((button) => {
  button.onclick = () => operation("选择文件", async () => {
    const selected = await window.oc.selectFile(button.dataset.file);
    if (selected) $(button.dataset.file === "releaseArchive" ? "release-archive" : "config-file").value = selected;
    $("index-key").value = ""; updateCreateControls(); return null;
  });
});
$("clear-config").onclick = () => { $("config-file").value = ""; $("index-key").value = ""; updateCreateControls(); };
async function initialize() {
  let result = await operation("读取 OC 状态", () => invoke("status"));
  let state = result?.state ?? result;
  if (state?.mode === "create" && state.phase === "stopped" && state.local?.installed) {
    result = await operation("启动主 OC", () => invoke("start")); state = result?.state ?? result;
  }
  if (state?.phase === "ready") await operation("打开 Workspace", () => window.oc.openWorkspace());
}
void initialize();
