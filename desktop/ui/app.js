"use strict";

const $ = (id) => document.getElementById(id);
let busy = false;
let verificationUrl = null;
let localInstallReady = false;
let accountBusy = false;
let accountTimer;
let accountPhase = "signed_out";
const accountErrors = {
  account_unavailable: "官方账户服务暂不可用。私有 OC 和本机运行不受影响。",
  sign_in_failed: "登录未完成，请回到 OC 重新发起；尚未改变连接或执行权限。",
  sign_in_expired: "本次登录已过期，请重新发起。",
  cancel_unconfirmed: "取消尚未得到官方确认。请求会过期；请勿把它当作已登录。",
  logout_failed: "退出账户尚未确认，请检查网络后重试。",
};
const phaseNames = {
  unconfigured: "尚未建立或加入", ready: "连接可用", offline: "连接暂不可达",
  stopped: "本机运行已停止", "authorization-required": "需要完成授权", error: "需要处理",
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
  $("account-state").textContent = waiting ? "已打开系统浏览器。确认后会自动回到 OC；连接和执行权限不会因此改变。"
    : signedIn ? (state.account?.email || "账户已连接；私有项目仍在你的 OC 中。")
      : "不必先登录才能下载和打开 OC。需要关联身份或方案时，再安全登录。";
  $("account-open").textContent = signedIn ? "账户与方案" : "在浏览器中登录";
  $("account-open").disabled = accountBusy || waiting;
  $("account-cancel").hidden = !waiting;
  $("account-logout").hidden = !signedIn;
  $("account-feedback").textContent = typeof state.error === "string"
    ? accountErrors[state.error] || `账户操作未完成（${state.error}）。`
    : state.error?.message || "";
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
    $("account-feedback").textContent = error.message || "账户服务暂不可用；你的私有 OC 连接未改变。";
    $("account-feedback").dataset.error = "true";
    $("account-open").disabled = false;
  }
}

function updateCreateControls() {
  $("indexing-config").hidden = !localInstallReady;
  $("indexing-config").disabled = !localInstallReady || Boolean($("config-file").value);
  $("create-submit").disabled = !localInstallReady;
  $("create-consent").disabled = !localInstallReady;
}

function render(result) {
  const state = result.state ?? result;
  const doctor = result.doctor ?? state.doctor;
  if (typeof doctor?.host_ready === "boolean") localInstallReady = doctor.host_ready;
  if (!("phase" in state)) {
    $("diagnostics").textContent = JSON.stringify(result, null, 2);
    return;
  }
  if ("phase" in state) {
    $("phase").textContent = phaseNames[state.phase] ?? "状态尚未确认";
    $("phase").dataset.phase = state.phase;
    const configured = Boolean(state.mode);
    $("first-run").hidden = configured;
    $("configured").hidden = !configured;
    $("connection-title").textContent = state.mode === "create"
      ? "这台电脑承载你的 OC"
      : state.mode === "join" ? "这台电脑连接已有 OC" : "从这里开始，或加入已有 OC";
    $("connection-detail").textContent = state.endpoint
      ? `${state.endpoint} · ${state.phase === "offline" ? "不会自动创建另一份主脑。" : "连接可用性不代表 Agent 已获准执行。"}`
      : "选择你的使用方式。安装和接入会复用 OC 已有的授权与运行流程。";
    $("start").hidden = state.mode !== "create";
    $("stop").hidden = state.mode !== "create";
    if (state.machineRef) $("machine-ref").value = state.machineRef;
    if (state.providerUrl) $("provider-url").value = state.providerUrl;
  }
  const authorization = result.authorization ?? state.authorization;
  verificationUrl = result.verificationUrl ?? authorization?.verificationUrl ?? null;
  const ownerPending = state.mode === "create" && state.phase === "authorization-required";
  $("agent-step").open = state.phase === "authorization-required" && !ownerPending;
  $("authorization-step").hidden = !verificationUrl;
  $("authorization-title").textContent = ownerPending ? "完成这份 OC 的首次身份设置" : "批准这台电脑的连接";
  $("authorization-detail").textContent = ownerPending
    ? "继续现有认领与 Owner 设置流程，完成后回到这里重新检查。首次身份设置不等于 Agent 已接入。"
    : "在授权页核对这台电脑与请求范围；批准后将一次性授权码填入下方的 Agent 接入步骤。";
  $("authorization-link").textContent = ownerPending ? "继续首次身份设置" : "打开设备授权页面";
  $("diagnostics").textContent = JSON.stringify(result, null, 2);
}

async function operation(label, task) {
  if (busy) return;
  busy = true;
  document.querySelectorAll("button, input, select").forEach((control) => { control.disabled = true; });
  feedback(`${label}…`);
  try {
    const result = await task();
    if (result) render(result);
    if (result?.doctor?.host_ready === false) {
      const failures = (result.doctor.checks ?? [])
        .filter((check) => check.status === "fail")
        .map((check) => `${check.summary}${check.remediation ? `\n${check.remediation}` : ""}`);
      feedback(`${label}：尚不满足安装条件。\n${failures.join("\n") || (result.doctor.failures ?? []).join("、")}`, true);
    } else {
      feedback(`${label}：已收到结果。请以当前状态及检查详情为准。`);
    }
    return result;
  } catch (error) {
    let message = error.message || "操作失败，结果尚未确认。";
    try { render(await invoke("status", {})); }
    catch (stateError) { message += `\n状态复核也未成功：${stateError.message}`; }
    if ($("phase").textContent === "正在检查") {
      $("phase").textContent = "状态未读取";
      $("phase").dataset.phase = "error";
      $("connection-title").textContent = "本机运行组件需要处理";
      $("connection-detail").textContent = "尚未确认连接或服务状态；没有因此创建新的 OC。";
    }
    feedback(message, true);
    return null;
  } finally {
    busy = false;
    document.querySelectorAll("button, input, select").forEach((control) => { control.disabled = false; });
    updateCreateControls();
    $("account-open").disabled = accountBusy || accountPhase === "waiting";
  }
}

function invoke(action, input) { return window.oc.invoke(action, input); }
function choose(kind) {
  $("create-form").hidden = kind !== "create";
  $("join-form").hidden = kind !== "join";
  $("choose-create").setAttribute("aria-pressed", String(kind === "create"));
  $("choose-join").setAttribute("aria-pressed", String(kind === "join"));
}

$("choose-create").onclick = () => {
  choose("create");
  localInstallReady = false;
  updateCreateControls();
  void operation("检查本机安装条件", () => invoke("doctor", {}));
};
$("choose-join").onclick = () => choose("join");
$("refresh").onclick = () => operation("重新检查", () => invoke(
  !$("first-run").hidden && !$("create-form").hidden ? "doctor" : "status", {},
));
$("doctor").onclick = () => operation("检查本机条件", () => invoke("doctor", {}));
$("create-form").onsubmit = async (event) => {
  event.preventDefault();
  if (!localInstallReady) {
    feedback("请先完成本机安装条件检查，再填写本机配置。", true);
    return;
  }
  const input = { confirmed: $("create-consent").checked };
  if ($("release-url").value.trim()) input.releaseUrl = $("release-url").value.trim();
  if ($("release-archive").value) input.releaseArchive = $("release-archive").value;
  if ($("config-file").value) input.configFile = $("config-file").value;
  else input.modelProvider = {
    provider: "openai-compatible",
    endpoint: $("index-endpoint").value.trim(),
    api_key: $("index-key").value,
    model: $("index-model").value.trim(),
    dimension: $("index-dimension").valueAsNumber,
  };
  if (!input.configFile && $("official-home").value.trim()) input.officialHome = $("official-home").value.trim();
  try { await operation("建立本机 OC", () => invoke("create", input)); }
  finally { $("index-key").value = ""; }
};
$("join-form").onsubmit = (event) => {
  event.preventDefault();
  void operation("连接已有 OC", () => invoke("join", {
    endpoint: $("endpoint").value.trim(), confirmed: $("join-consent").checked,
  }));
};
$("workspace").onclick = () => operation("打开 OC 界面", () => window.oc.openWorkspace());
$("account-open").onclick = () => accountOperation("open");
window.oc.onAccountState((state) => renderAccount(state));
$("account-cancel").onclick = () => accountOperation("cancel");
$("account-logout").onclick = () => {
  if (window.confirm("退出官方账户？这不会撤销机器授权、停止 Agent 或断开私有 OC。")) void accountOperation("logout");
};
$("start").onclick = () => operation("启动本机 OC", () => invoke("start", { confirmed: true }));
$("stop").onclick = () => {
  if (!window.confirm("这台电脑承载主脑。停止后，已连接的机器将暂时无法访问。项目数据不会删除。")) return;
  void operation("停止本机 OC", () => invoke("stop", { confirmed: true }));
};
$("connect-agent").onclick = () => {
  const input = { agent: $("agent").value, confirmed: true };
  if ($("authorization-code").value.trim()) input.code = $("authorization-code").value.trim();
  $("authorization-code").value = "";
  void operation("接入 Agent", () => invoke("connect-agent", input));
};
$("authorization-link").onclick = () => operation("打开设备授权页", () => window.oc.openExternal(verificationUrl));
$("enable-execution").onclick = () => operation("启用受管执行", () => invoke("enable-execution", {
  confirmed: $("execution-consent").checked,
  providerUrl: $("provider-url").value.trim(),
  machineRef: $("machine-ref").value.trim(),
}));
$("disable-execution").onclick = () => operation("停止本机受管执行", () => invoke("disable-execution", { confirmed: true }));
$("disconnect").onclick = () => operation("断开本机连接", () => invoke("disconnect", { confirmed: $("disconnect-consent").checked }));
$("prepare-uninstall").onclick = async () => {
  const result = await operation("准备卸载", () => invoke("prepare-uninstall", {
    confirmed: $("uninstall-consent").checked,
  }));
  if (result?.safeToUninstall) {
    feedback("卸载准备已完成，数据已保留。可以关闭 OC，再通过系统卸载应用；Mac 可以将 OC 移入废纸篓。");
  }
};
document.querySelectorAll("[data-file]").forEach((button) => {
  button.onclick = () => operation("选择文件", async () => {
    const selected = await window.oc.selectFile(button.dataset.file);
    if (selected) {
      $(button.dataset.file === "releaseArchive" ? "release-archive" : "config-file").value = selected;
      if (button.dataset.file === "configFile") {
        $("index-key").value = "";
        updateCreateControls();
      }
    }
    return null;
  });
  $("clear-config").onclick = () => {
    $("config-file").value = "";
    $("index-key").value = "";
    updateCreateControls();
  };
});
async function initialize() {
  let result = await operation("读取本机连接", () => invoke("status", {}));
  let state = result?.state ?? result;
  if (state?.mode === "create" && state.phase === "stopped" && state.local?.installed) {
    result = await operation("启动本机 OC", () => invoke("start", { confirmed: true }));
    state = result?.state ?? result;
  }
  if (state?.phase === "ready") {
    await operation("打开 OC 界面", () => window.oc.openWorkspace());
  }
}
void initialize();
