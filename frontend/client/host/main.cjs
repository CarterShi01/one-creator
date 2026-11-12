"use strict";

// OC desktop client.  The whole interface is bundled in the installer and served
// from the oc-app:// protocol; the connected OC server only answers data requests,
// which this process sends with the device's application session attached.

const { app, BrowserWindow, Menu, Tray, nativeImage, ipcMain, dialog, shell, protocol, net, safeStorage } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { endpoint, externalUrl, request, trustedAppSender, productState, serverCompatibility } = require("./lib/policy.cjs");
const { invokeRuntime, runtimeCommand } = require("./lib/runtime.cjs");
const { appLink } = require("./lib/app-link.cjs");
const { HEADER } = require("./lib/layout.cjs");
const { navigateView } = require("./lib/view-navigation.cjs");
const { APP_ORIGIN, APP_SCHEME, CONTENT_SECURITY_POLICY, isAppUrl, resolveAppFile } = require("./lib/app-protocol.cjs");
const { createApiProxy } = require("./lib/api-proxy.cjs");
const { openPathRequest } = require("./lib/open-path.cjs");
const { createCredentialStore } = require("./lib/credential-store.cjs");
const { createDeviceAuth, deviceLabel } = require("./lib/device-auth.cjs");
const { DesktopUpdater } = require("./lib/desktop-updater.cjs");

protocol.registerSchemesAsPrivileged([{
  scheme: APP_SCHEME,
  privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true },
}]);

const iconPath = path.join(__dirname, "assets", "oc.png");
const testMode = !app.isPackaged && process.env.OC_DESKTOP_TEST === "1";
const prepareUninstallMode = process.argv.filter((argument) => argument === "--prepare-uninstall").length === 1;
const data = productState(process.argv, app.getPath("home"));
if (data.custom) app.setPath("userData", path.join(data.root, "browser-profile"));
if (testMode && process.env.OC_DESKTOP_TEST_STATE) app.setPath("userData", process.env.OC_DESKTOP_TEST_STATE);

let window;
let tray;
let busy = false;
let quitting = false;
let pendingAppLink = process.argv.find((argument) => argument.startsWith("contextoctopus:"));
let lastState = { mode: null, endpoint: null, phase: "unconfigured" };
let currentOrigin = null;
let statusTimer;

/** The bundled interface: packaged next to main.cjs, or the client app build in development. */
function appRoot() {
  const candidates = [
    process.env.OC_DESKTOP_APP_ROOT,
    path.join(__dirname, "app"),
    path.join(__dirname, "..", "dist"),
  ].filter(Boolean);
  const found = candidates.find((candidate) => fs.existsSync(path.join(candidate, "index.html")));
  if (!found) throw new Error("OC 界面文件缺失，请重新安装。");
  return found;
}

function authorize(event) {
  if (!window || !trustedAppSender(event, window.webContents, APP_ORIGIN)) {
    throw new Error("只有 OC 本机界面可以执行此操作。");
  }
}

function notify(channel, value) {
  if (window && !window.isDestroyed()) window.webContents.send(channel, value);
}

const updater = new DesktopUpdater({
  fetcher: (url, init) => net.fetch(url, init),
  currentVersion: app.getVersion(), userData: app.getPath("userData"),
  packaged: app.isPackaged, resourcesPath: process.resourcesPath, executablePath: process.execPath,
  onChange: (state) => notify("oc:update-state", state),
});

function rememberState(state) {
  lastState = state;
  try { currentOrigin = state?.endpoint ? endpoint(state.endpoint) : null; } catch { currentOrigin = null; }
}

async function invoke(action, input = {}) {
  if (busy) throw new Error("另一项 OC 操作仍在进行，请等待它结束后再检查状态。");
  busy = true;
  try {
    const command = testMode && process.env.OC_DESKTOP_TEST_RUNTIME
      ? { file: process.execPath, args: [process.env.OC_DESKTOP_TEST_RUNTIME] }
      : runtimeCommand({
        packaged: app.isPackaged, resourcesPath: process.resourcesPath,
        python: app.isPackaged ? undefined : process.env.OC_DESKTOP_PYTHON || "python3",
      });
    if (testMode) process.env.ELECTRON_RUN_AS_NODE = "1";
    let result;
    try {
      result = await invokeRuntime(command, {
        action, input, stateRoot: testMode ? path.join(app.getPath("userData"), "connection") : data.root,
      });
    } finally { if (testMode) delete process.env.ELECTRON_RUN_AS_NODE; }
    if (result.state) rememberState(result.state);
    else if ("phase" in result) rememberState(result);
    notify("oc:connection-state", lastState);
    return result;
  } finally { busy = false; }
}

const credentials = createCredentialStore({
  file: path.join(app.getPath("userData"), "oc-device-sessions.json"),
  // Linux UI CI has no desktop keyring. Keep its disposable profile usable
  // without weakening a packaged application, which always uses safeStorage.
  encrypt: (value) => testMode ? Buffer.from(value, "utf8") : safeStorage.encryptString(value),
  decrypt: (buffer) => testMode ? buffer.toString("utf8") : safeStorage.decryptString(buffer),
  available: () => testMode || safeStorage.isEncryptionAvailable(),
});

/** A random id created once per installation profile; part of the device label. */
function installId() {
  const file = path.join(app.getPath("userData"), "oc-install-id");
  try {
    const existing = fs.readFileSync(file, "utf8").trim();
    if (/^[a-f0-9]{32}$/.test(existing)) return existing;
  } catch { /* first run */ }
  const created = require("node:crypto").randomBytes(16).toString("hex");
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, created, { mode: 0o600 });
  return created;
}

const deviceAuth = createDeviceAuth({
  store: credentials,
  label: deviceLabel(undefined, undefined, installId()),
  fetch: (url, init) => net.fetch(url, init),
  openBrowser: (url) => shell.openExternal(url),
  onChange: (state) => notify("oc:auth-state", state),
});

const apiProxy = createApiProxy({
  fetch: (url, init) => net.fetch(url, init),
  getConnection: async () => {
    if (!currentOrigin) return null;
    const saved = credentials.get(currentOrigin);
    return { origin: currentOrigin, token: saved?.token ?? null };
  },
  // A 401 from one route can mean "this route needs something else"; drop the
  // device sign-in only when the session probe confirms it is no longer valid.
  onUnauthorized: async (origin) => {
    const saved = credentials.get(origin);
    if (!saved) return;
    try {
      const response = await net.fetch(`${origin}/v1/me`, {
        headers: { accept: "application/json", authorization: `Bearer ${saved.token}` }, redirect: "manual",
      });
      const probe = response.ok ? await response.json() : null;
      if (probe && probe.authed === false) deviceAuth.forget(origin);
    } catch { /* unreachable: keep the sign-in */ }
  },
});

async function compatibility() {
  if (!currentOrigin) return { compatible: false, reason: "not_connected" };
  try {
    const response = await net.fetch(`${currentOrigin}/v1/server-info`, {
      headers: { accept: "application/json" }, redirect: "manual",
    });
    if (!response.ok) return { compatible: false, reason: "server_info_unavailable" };
    return serverCompatibility(await response.json());
  } catch { return { compatible: false, reason: "unreachable" }; }
}

async function officialOrigin() {
  try {
    const config = await invoke("account-service");
    if (config.available && config.officialOrigin) return endpoint(config.officialOrigin);
  } catch { /* Fall back to the origin this build was released with. */ }
  return endpoint(require("./package.json").ocOfficialHome);
}

async function openAccount() {
  const origin = await officialOrigin();
  if (!testMode && new URL(origin).protocol !== "https:") throw new Error("官方账户入口必须使用 HTTPS。");
  await shell.openExternal(`${origin}/account`);
  return { opened: true };
}

function load(route) {
  return window.loadURL(`${APP_ORIGIN}${route}`);
}

async function handleAppLink(raw) {
  const link = appLink(raw);
  if (!window || window.isDestroyed()) { pendingAppLink = raw; return { opened: false }; }
  resumeWindow();
  if (link.action === "account") return openAccount();
  if (link.action === "connection") { await load("/connect"); return { opened: true }; }
  if (link.action === "connect") { await load(`/connect?endpoint=${encodeURIComponent(link.origin)}`); return { opened: true }; }
  return { opened: true };
}

async function confirmExternal(raw) {
  const url = externalUrl(raw);
  const { response } = await dialog.showMessageBox(window, {
    type: "question", buttons: ["取消", "打开浏览器"], defaultId: 0, cancelId: 0,
    message: "打开外部页面？", detail: new URL(url).origin,
  });
  if (response === 1) await shell.openExternal(url);
  return { opened: response === 1 };
}

/** Links inside the bundled app: client routes stay, handbook and outside links open in the browser. */
async function openLink(raw) {
  if (typeof raw === "string" && raw.startsWith("contextoctopus:")) return handleAppLink(raw);
  let target;
  try { target = new URL(raw); } catch { throw new Error("无效的链接。"); }
  if (isAppUrl(target) && target.pathname.startsWith("/handbook") && currentOrigin) {
    await shell.openExternal(`${currentOrigin}${target.pathname}${target.search}${target.hash}`);
    return { opened: true };
  }
  return confirmExternal(raw);
}

function resumeWindow() {
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
}

function showConnection() {
  resumeWindow();
  void load("/connect");
}

function showUpdates() {
  resumeWindow();
  void load("/connect?updates=1");
}

function background() {
  if (!tray) {
    const icon = nativeImage.createFromPath(iconPath);
    if (icon.isEmpty()) throw new Error("OC 应用图标缺失，请修复安装。");
    tray = new Tray(icon.resize({ width: 16, height: 16 }));
    tray.setToolTip("OC 主机正在后台运行");
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: "打开 OC", click: resumeWindow },
      { label: "连接与运行状态", click: showConnection },
      { label: "检查更新", click: showUpdates },
      { label: "退出 OC…", click: () => { resumeWindow(); window.close(); } },
    ]));
    tray.on("click", resumeWindow);
  }
  window.hide();
}

async function closeWindow(event) {
  if (quitting || (testMode && process.env.OC_DESKTOP_TEST_CLOSE !== "1")) return;
  event.preventDefault();
  if (busy) { await dialog.showMessageBox(window, { message: "OC 操作仍在进行，请完成后再退出。" }); return; }
  if (!lastState.mode || lastState.viewerOnly) {
    quitting = true;
    tray?.destroy();
    app.quit();
    return;
  }
  try { await invoke("status"); }
  catch (error) {
    const { response } = await dialog.showMessageBox(window, {
      type: "warning", buttons: ["取消", "仅退出界面"], defaultId: 0, cancelId: 0,
      message: "无法确认本机运行状态", detail: `${error.message}\n仅退出界面不会停止本机服务。`,
    });
    if (response === 1) { quitting = true; app.quit(); }
    return;
  }
  if (lastState.mode !== "create") {
    const { response } = await dialog.showMessageBox(window, {
      type: "warning", buttons: ["取消", "仅退出界面"], defaultId: 0, cancelId: 0,
      message: "保留旧版 Agent 接入",
      detail: "旧版桌面认领的 Agent 授权和运行组件将保留。退出界面不会停止它们；清理请使用原有明确退出流程。",
    });
    if (response === 1) { quitting = true; tray?.destroy(); app.quit(); }
    return;
  }
  const { response } = await dialog.showMessageBox(window, {
    type: "question", buttons: ["取消", "继续后台运行", "停止本机运行并退出"],
    defaultId: 0, cancelId: 0, message: "关闭 OC",
    detail: "停止这台电脑上的主机后，已连接设备将暂时不可达。Agent 独立运行组件不随界面退出停止，项目不会删除。",
  });
  if (response === 1) { try { background(); } catch (error) { dialog.showErrorBox("无法转入后台", error.message); } return; }
  if (response !== 2) return;
  try {
    await invoke("stop", { confirmed: true });
    quitting = true;
    tray?.destroy();
    app.quit();
  } catch (error) { dialog.showErrorBox("尚未安全停止", error.message); }
}

function serveApp(root) {
  protocol.handle(APP_SCHEME, async (request) => {
    const resolved = resolveAppFile(root, request.url, (file) => {
      try { return fs.statSync(file).isFile(); } catch { return false; }
    });
    if (resolved.status !== 200) return new Response(null, { status: resolved.status });
    const response = await net.fetch(pathToFileURL(resolved.file).href);
    return new Response(response.body, {
      status: 200,
      headers: {
        "content-type": resolved.contentType,
        "content-security-policy": CONTENT_SECURITY_POLICY,
        "x-content-type-options": "nosniff",
        "cache-control": "no-cache",
      },
    });
  });
}

if (prepareUninstallMode) {
  // The NSIS uninstaller invokes the already installed, signed application.
  // It in turn drives the same bundled facade as the UI, with no shell and no
  // dependency on system Python. This path intentionally runs before the GUI
  // single-instance lock so cleanup can proceed if a stale Client remains.
  app.whenReady().then(async () => {
    if (!app.isPackaged) throw new Error("卸载准备只允许由已安装的 OC 执行。");
    const command = runtimeCommand({ packaged: true, resourcesPath: process.resourcesPath });
    const result = await invokeRuntime(command, {
      action: "prepare-uninstall", input: { confirmed: true }, stateRoot: data.root,
    }, { timeout: 1800000 });
    if (result.safeToUninstall !== true) throw new Error("OC 未确认可以安全卸载。");
    app.exit(0);
  }).catch(() => app.exit(1));
} else if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", (_event, argv) => {
    const link = argv.find((argument) => argument.startsWith("contextoctopus:"));
    if (link) void handleAppLink(link).catch((error) => dialog.showErrorBox("无效的应用链接", error.message));
    else if (window) resumeWindow();
  });
  app.on("open-url", (event, url) => {
    event.preventDefault();
    void handleAppLink(url).catch((error) => dialog.showErrorBox("无效的应用链接", error.message));
  });
  app.on("activate", () => { if (window) resumeWindow(); });
  app.on("before-quit", (event) => {
    if (!quitting && !testMode && window && !window.isDestroyed()) { event.preventDefault(); window.close(); }
  });
  app.whenReady().then(async () => {
    serveApp(appRoot());
    window = new BrowserWindow({
      width: 1360, height: 940, minWidth: 900, minHeight: 640,
      title: "OC", icon: iconPath, backgroundColor: "#f3f6f8",
      ...(process.platform === "win32" ? {
        titleBarStyle: "hidden",
        titleBarOverlay: { color: "#f7f9fa", symbolColor: "#18242d", height: HEADER },
        autoHideMenuBar: true,
      } : process.platform === "darwin" ? { titleBarStyle: "hiddenInset" } : {}),
      webPreferences: {
        preload: path.join(__dirname, "preload.cjs"), nodeIntegration: false,
        contextIsolation: true, sandbox: true, webSecurity: true,
      },
    });
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: "OC", submenu: [
        { label: "连接与运行状态", click: showConnection },
        { label: "检查更新…", click: showUpdates },
        { label: "账户与套餐", click: () => { void openAccount().catch((error) => dialog.showErrorBox("账户暂不可用", error.message)); } },
        { label: "退出…", accelerator: "CmdOrCtrl+Q", click: () => window.close() },
      ] },
      { label: "编辑", submenu: [{ role: "undo" }, { role: "redo" }, { type: "separator" }, { role: "cut" }, { role: "copy" }, { role: "paste" }, { role: "selectAll" }] },
      { label: "工作面", submenu: [
        { label: "后退", accelerator: "Alt+Left", click: () => { try { navigateView(window.webContents, "back"); } catch { /* nothing to go back to */ } } },
        { label: "前进", accelerator: "Alt+Right", click: () => { try { navigateView(window.webContents, "forward"); } catch { /* nothing to go forward to */ } } },
        { label: "刷新", accelerator: "CmdOrCtrl+R", click: () => { try { navigateView(window.webContents, "reload"); } catch { /* not loaded yet */ } } },
      ] },
    ]));
    const contents = window.webContents;
    contents.on("will-navigate", (event, raw) => {
      let target;
      try { target = new URL(raw); } catch { event.preventDefault(); return; }
      if (isAppUrl(target) && !target.pathname.startsWith("/handbook")) return;
      event.preventDefault();
      void openLink(raw).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
    });
    contents.on("will-redirect", (event, raw) => {
      if (!raw.startsWith(`${APP_ORIGIN}/`)) event.preventDefault();
    });
    contents.on("will-attach-webview", (event) => event.preventDefault());
    contents.setWindowOpenHandler(({ url }) => {
      void openLink(url).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
      return { action: "deny" };
    });
    contents.session.setPermissionRequestHandler((_contents, permission, callback) => callback(permission === "clipboard-sanitized-write"));
    contents.session.setPermissionCheckHandler((_contents, permission) => permission === "clipboard-sanitized-write");
    window.on("close", (event) => { void closeWindow(event); });
    window.on("closed", () => { clearInterval(statusTimer); });

    ipcMain.handle("oc:invoke", async (event, value) => {
      authorize(event);
      const validated = request(value);
      const result = await invoke(validated.action, validated.input);
      if (validated.action === "disconnect-view" || (validated.action === "prepare-uninstall" && result.safeToUninstall)) {
        notify("oc:auth-state", deviceAuth.state(null));
      }
      return result;
    });
    ipcMain.handle("oc:api", async (event, value) => { authorize(event); return apiProxy(value); });
    ipcMain.handle("oc:compatibility", async (event) => { authorize(event); return compatibility(); });
    ipcMain.handle("oc:update", async (event, value) => {
      authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value)
          || !["status", "check", "authorize", "download", "install"].includes(value.action)
          || Object.keys(value).some((key) => !["action", "code"].includes(key))) {
        throw new Error("不支持的更新操作。");
      }
      if (value.action !== "authorize" && Object.keys(value).length !== 1) throw new Error("更新操作包含多余字段。");
      if (value.action === "status") return updater.status();
      if (value.action === "check") return updater.check();
      if (value.action === "authorize") {
        if (Object.keys(value).length !== 2 || typeof value.code !== "string") throw new Error("内测码无效。");
        return updater.authorize(value.code);
      }
      if (value.action === "download") return updater.download();

      const { response } = await dialog.showMessageBox(window, {
        type: "question", buttons: ["取消", "升级并重启"], defaultId: 1, cancelId: 0,
        message: "安装已验证的 OC 更新？",
        detail: "OC 将关闭并重新启动。你的项目、账户登录和中心 OC 连接会保留。",
      });
      if (response !== 1) return updater.status();
      const plan = await updater.installPlan({
        resourcesPath: process.resourcesPath, installDirectory: path.dirname(process.execPath),
        stateRoot: data.root, executablePath: process.execPath,
        parentPid: process.pid, receiptPath: path.join(app.getPath("userData"), "updates", "last-update.json"),
      });
      if (lastState.mode === "create") await invoke("stop", { confirmed: true });
      const child = spawn(plan.file, plan.args, { detached: true, windowsHide: true, stdio: "ignore" });
      await new Promise((resolve, reject) => {
        child.once("spawn", resolve);
        child.once("error", reject);
      });
      child.unref();
      updater.set({ phase: "installing", error: null });
      quitting = true;
      tray?.destroy();
      app.quit();
      return updater.status();
    });
    ipcMain.handle("oc:auth", async (event, action) => {
      authorize(event);
      if (!["status", "signin", "cancel", "signout"].includes(action)) throw new Error("不支持的登录操作。");
      if (action === "cancel") return deviceAuth.cancel();
      if (!currentOrigin) return { phase: "signed_out", origin: null };
      if (action === "status") return deviceAuth.state(currentOrigin);
      if (action === "signout") return deviceAuth.signOut(currentOrigin);
      try { return await deviceAuth.begin(currentOrigin); }
      catch (error) { return { ...deviceAuth.state(currentOrigin), error: error.message }; }
    });
    ipcMain.handle("oc:account", async (event) => { authorize(event); return openAccount(); });
    ipcMain.handle("oc:menu", async (event) => {
      authorize(event);
      const menu = Menu.getApplicationMenu();
      if (!menu) throw new Error("应用菜单尚未就绪。");
      menu.popup({ window });
      return { opened: true };
    });
    ipcMain.handle("oc:external", async (event, value) => { authorize(event); return confirmExternal(value); });
    ipcMain.handle("oc:open-path", async (event, value) => {
      authorize(event);
      const target = openPathRequest(value, currentOrigin);
      const result = await shell.openPath(target);
      return { opened: result === "" };
    });

    await load("/connect?auto=1");
    if (process.platform === "win32" && process.arch === "x64") {
      void updater.check().catch(() => { /* The update panel reports a bounded error or asks for preview access. */ });
    }
    statusTimer = setInterval(() => {
      if (!window.isVisible() || busy || !lastState.viewerOnly) return;
      void invoke("status").catch(() => {
        notify("oc:connection-state", { ...lastState, phase: "error" });
      });
    }, 30_000);
    statusTimer.unref();
    if (pendingAppLink) {
      const link = pendingAppLink;
      pendingAppLink = null;
      try { await handleAppLink(link); } catch (error) { dialog.showErrorBox("无法打开 OC", error.message); }
    }
  }).catch((error) => { dialog.showErrorBox("OC 启动失败", error.message); quitting = true; app.quit(); });
}
app.on("window-all-closed", () => { if (testMode || quitting) app.quit(); });
