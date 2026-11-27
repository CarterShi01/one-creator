"use strict";

// OC desktop client.  The whole interface is bundled in the installer and served
// from the oc-app:// protocol; the connected OC server only answers data requests,
// which this process sends with the device's application session attached.

const { app, BrowserWindow, Menu, Tray, nativeImage, ipcMain, dialog, shell, protocol, net, safeStorage, screen, Notification, globalShortcut, clipboard, autoUpdater: updaterLifecycle } = require("electron");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { endpoint, externalUrl, request, trustedAppSender, productState, serverCompatibility } = require("./lib/policy.cjs");
const { invokeRuntime, runtimeCommand } = require("./lib/runtime.cjs");
const { appLink } = require("./lib/app-link.cjs");
const { APP_ORIGIN, APP_SCHEME, CONTENT_SECURITY_POLICY, isAppUrl, resolveAppFile } = require("./lib/app-protocol.cjs");
const { apiRequest, createApiProxy } = require("./lib/api-proxy.cjs");
const { openPathRequest } = require("./lib/open-path.cjs");
const { createCredentialStore } = require("./lib/credential-store.cjs");
const { createDeviceAuth, deviceLabel } = require("./lib/device-auth.cjs");
const { createDesktopUpdater } = require("./lib/mac-updater.cjs");
const { createAppUpdates, installConfirmation } = require("./lib/app-updates.cjs");
const { launchUpdateWorker } = require("./lib/desktop-updater.cjs");
const { createHosting, hostingCommand, linuxAutostart, terminalLaunch } = require("./lib/hosting.cjs");
const { createDiagnostics, diagnosticOperationId } = require("./lib/diagnostics.cjs");
const { createDiagnosticRequest, createDiagnosticFetch } = require("./lib/diagnostic-request.cjs");
const { createConnectionHeartbeat, probeLive } = require("./lib/connection-heartbeat.cjs");
const { createQueryPersistence } = require("./lib/query-persistence.cjs");
const { createResourceStream } = require("./lib/resource-stream.cjs");
const { createWindowState, visibleBounds, workspaceRoute } = require("./lib/window-state.cjs");
const { commandMetadata, commandMenuTemplate, macIdleMenuTemplate, HOST_COMMANDS } = require("./lib/command-menu.cjs");
const { closeIntent, dockMenuTemplate, hideWindow, presentForDialog, showHidden } = require("./lib/mac-lifecycle.cjs");
const { followHeader, macWindowOptions, reportFullScreen, titleBarOverlayHeight } = require("./lib/mac-chrome.cjs");
const { DEFAULT_WINDOW_COLORS, applyWindowColors, windowColorOptions, windowColors } = require("./lib/window-colors.cjs");
const { AsyncLocalStorage } = require("node:async_hooks");
const { createDesktopSettings } = require("./lib/desktop-settings.cjs");
const { createGlobalShortcut } = require("./lib/global-shortcut.cjs");
const { createDesktopNotifications } = require("./lib/desktop-notifications.cjs");
const { createUpdater, prepareUpdateRuntime, restoreUpdateRuntime } = require("./lib/updater.cjs");
const { createRuntimeOperationGate } = require("./lib/runtime-operation.cjs");
const { writeClipboard } = require("./lib/clipboard.cjs");
const packageMetadata = require("./package.json");

protocol.registerSchemesAsPrivileged([{
  scheme: APP_SCHEME,
  privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true },
}]);

const iconPath = path.join(__dirname, "assets", "oc.png");
const testMode = !app.isPackaged && process.env.OC_DESKTOP_TEST === "1";
const prepareUninstallMode = process.argv.filter((argument) => argument === "--prepare-uninstall").length === 1;
const startInBackground = process.argv.includes("--background");
const data = productState(process.argv, app.getPath("home"));
if (data.custom) app.setPath("userData", path.join(data.root, "browser-profile"));
if (testMode && process.env.OC_DESKTOP_TEST_STATE) app.setPath("userData", process.env.OC_DESKTOP_TEST_STATE);
const diagnostics = createDiagnostics({ directory: path.join(app.getPath("userData"), "logs") });
const operationContext = new AsyncLocalStorage();
const windowContext = new AsyncLocalStorage();
const log = (type, content, operationId = operationContext.getStore() ?? null) => diagnostics.append({ type, content, operationId });
const dataFetch = createDiagnosticFetch({ fetch: (url, init) => net.fetch(url, init), log });
log("lifecycle", { event: "start", version: app.getVersion(), system: process.platform });
process.on("uncaughtExceptionMonitor", (error) => log("error", { event: "main-error", error: error.name }));
app.on("will-quit", () => log("lifecycle", { event: "quit" }));

const windows = new Map();
const windowIds = new WeakMap();
const windowCommands = new Map();
const pendingQuitPrompts = new Map();
let focusedWindow = null;
let windowState;
let windowIdentity = null;
let windowSaveTimer;
let tray;
const runtimeOperations = createRuntimeOperationGate();
let quitting = false;
/** False until the interface can be served; macOS may activate the application before that. */
let interfaceReady = false;
let pendingAppLink = process.argv.find((argument) => argument.startsWith("contextoctopus:"));
// Set only by this person pressing 连接我的 OC here: for a short while, the OC
// they then pick on their account page is connected without asking again.
const CONNECT_CHOICE_MS = 10 * 60 * 1000;
let connectChoiceUntil = 0;
/** The OC just chosen that way, handed to the interface once and then forgotten. */
let chosenOc = null;
let lastState = { mode: null, endpoint: null, phase: "unconfigured" };
let currentOrigin = null;
let statusTimer;
let queryPersistence;
let resourceStream;
let compatibilityProbe = null;
let desktopSettings;
let globalKey;
let messageNotifications;
let updaterService;
let notificationError = null;
let updateResumeError = null;

function loginItemStatus() {
  if (!["win32", "darwin"].includes(process.platform)) return { enabled: false, supported: false, error: null };
  try {
    const options = process.platform === "win32" ? { path: process.execPath, args: ["--background"] } : undefined;
    const value = app.getLoginItemSettings(options);
    return { enabled: value.openAtLogin === true, supported: true, error: null };
  } catch {
    return { enabled: false, supported: true, error: "无法读取系统的登录启动设置。" };
  }
}

function configureLoginItem(enabled) {
  try {
    app.setLoginItemSettings(process.platform === "win32"
      ? { openAtLogin: enabled, path: process.execPath, args: ["--background"] }
      : { openAtLogin: enabled });
  } catch {
    throw new Error("没有改成，请检查系统是否允许 OC 管理登录启动项。");
  }
  const result = loginItemStatus();
  if (result.error || result.enabled !== enabled) throw new Error(result.error || "系统没有接受登录启动设置。");
}

function wasOpenedAtLogin() {
  if (startInBackground) return true;
  if (process.platform !== "darwin") return false;
  try { return app.getLoginItemSettings().wasOpenedAtLogin === true; } catch { return false; }
}

function desktopStatus() {
  return {
    notifications: { enabled: desktopSettings?.state.notifications ?? false, supported: Notification.isSupported(), error: notificationError },
    shortcut: globalKey?.state() ?? { accelerator: "CommandOrControl+Shift+Space", registered: false, error: null },
    autostart: loginItemStatus(),
    storageError: desktopSettings?.error ?? null,
  };
}
function desktopChanged() { notify("oc:desktop-state", desktopStatus()); }
function notificationScope() {
  const cache = queryPersistence?.state;
  return cache?.identity && cache.identity.server === currentOrigin ? { ...cache.identity, epoch: cache.epoch } : null;
}
function sameNotificationScope(scope) {
  const current = notificationScope();
  return current && scope && current.epoch === scope.epoch && current.server === scope.server
    && current.account === scope.account && current.revision === scope.revision;
}
async function openNotification(href, scope) {
  if (!sameNotificationScope(scope)) return;
  const route = workspaceRoute(href);
  const window = activeWindow();
  if (!window) { await createProductWindow(route); return; }
  resumeWindow();
  window.webContents.send("oc:navigate", route);
}

function activeWindow() {
  const scoped = windowContext.getStore();
  if (scoped && !scoped.isDestroyed() && windows.has(scoped.id)) return scoped;
  const focused = BrowserWindow.getFocusedWindow();
  if (focused && windows.has(focused.id)) return focused;
  if (focusedWindow && !focusedWindow.isDestroyed()) return focusedWindow;
  return [...windows.values()].find((window) => !window.isDestroyed()) ?? null;
}

function saveWindows() {
  clearTimeout(windowSaveTimer);
  if (!windowState) return;
  const records = [...windows.values()].filter((window) => !window.isDestroyed()).map((window) => ({
    id: windowIds.get(window),
    route: workspaceRoute(isAppUrl(window.webContents.getURL()) ? window.webContents.getURL() : "/cockpit", { connection: true }),
    bounds: window.getNormalBounds(), maximized: window.isMaximized(),
  }));
  windowState.save(records, queryPersistence?.state.identity ?? null);
}

function scheduleWindowSave() {
  clearTimeout(windowSaveTimer);
  windowSaveTimer = setTimeout(saveWindows, 150);
  windowSaveTimer.unref();
}

async function invokeHostCommand(id, window = activeWindow()) {
  if (!window || !HOST_COMMANDS.has(id)) throw new TypeError("不支持的本机命令。");
  if (id === "app.quit") return windowContext.run(window, quitApplication);
  if (id === "app.export-logs") return windowContext.run(window, exportDiagnostics);
  const methods = { "edit.undo": "undo", "edit.redo": "redo", "edit.cut": "cut",
    "edit.copy": "copy", "edit.paste": "paste", "edit.select-all": "selectAll" };
  window.webContents[methods[id]]();
}

function showCommandMenu(window) {
  const commands = windowCommands.get(window.id);
  if (!commands) return;
  const invoke = (id) => {
    const target = activeWindow();
    const selectedCommand = target && windowCommands.get(target.id)?.find((candidate) => candidate.id === id);
    if (!selectedCommand?.enabled) { dialog.showErrorBox("命令不可用", "请在当前窗口选择可用命令。"); return; }
    if (HOST_COMMANDS.has(id)) {
      void windowContext.run(target, command(selectedCommand.label, () => invokeHostCommand(id, target)))
        .catch((error) => dialog.showErrorBox("命令未能完成", error.message));
    } else target.webContents.send("oc:command", id);
  };
  Menu.setApplicationMenu(Menu.buildFromTemplate(commandMenuTemplate(commands, invoke)));
}

/** macOS, no window showing: the menu bar offers the way back and the confirmed way out. */
function showIdleMenu() {
  if (process.platform !== "darwin") return;
  Menu.setApplicationMenu(Menu.buildFromTemplate(macIdleMenuTemplate({
    open: resumeWindow, quit: () => { void quitApplication(); },
  })));
}

/** macOS: out of sight, still in the Dock. Nothing is stopped. */
function hideToDock(window) {
  hideWindow(window);
  showIdleMenu();
}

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
  const window = BrowserWindow.fromWebContents(event.sender);
  if (!window || !windows.has(window.id) || !trustedAppSender(event, window.webContents, APP_ORIGIN)) {
    throw new Error("只有 OC 本机界面可以执行此操作。");
  }
  return window;
}

function changedConnectionResponse() {
  return {
    status: 409, headers: { "content-type": "application/json", "x-oc-local-error": "connection_changed" },
    body: JSON.stringify({ error: "connection_changed" }),
  };
}

function handle(channel, callback) {
  ipcMain.handle(channel, (event, value, operationId = null, connectionEpoch = null) => {
    const window = authorize(event);
    if (connectionEpoch !== null && (!Number.isSafeInteger(connectionEpoch) || connectionEpoch !== queryPersistence.state.epoch)) {
      log("error", { event: "scope-changed" }, diagnosticOperationId(operationId));
      if (channel === "oc:api") {
        return { ...changedConnectionResponse(), connectionEpoch: queryPersistence.state.epoch };
      }
      throw new Error("连接或账号已改变，请重新读取后再操作。");
    }
    return windowContext.run(window, () => operationContext.run(diagnosticOperationId(operationId), async () => {
      const result = await callback(event, value);
      if (result && typeof result === "object" && !Array.isArray(result)) {
        return { ...result, connectionEpoch: queryPersistence.state.epoch };
      }
      return result;
    }));
  });
}

function command(name, callback) {
  return () => {
    const operationId = require("node:crypto").randomUUID();
    log("action", { event: "command", control: "menu", name }, operationId);
    return operationContext.run(operationId, callback);
  };
}

function notify(channel, value, except = null) {
  for (const window of windows.values()) {
    if (!window.isDestroyed() && window.webContents.id !== except) window.webContents.send(channel, value);
  }
}

/** The one OC application updater the page sees (see lib/app-updates.cjs); set right below. */
let appUpdates = null;
function publishAppUpdate(fallback) {
  notify("oc:update-state", appUpdates ? appUpdates.status() : fallback);
}
const desktopUpdater = createDesktopUpdater({
  fetcher: (url, init) => net.fetch(url, init),
  currentVersion: app.getVersion(), userData: app.getPath("userData"),
  packaged: app.isPackaged, resourcesPath: process.resourcesPath, executablePath: process.execPath,
  onChange: (state) => publishAppUpdate(state),
});
appUpdates = createAppUpdates({
  stable: () => updaterService, transactional: desktopUpdater, currentVersion: app.getVersion(),
  resumeError: () => updateResumeError,
});
function rememberState(state) {
  const previous = currentOrigin;
  lastState = state;
  try { currentOrigin = state?.endpoint ? endpoint(state.endpoint) : null; } catch { currentOrigin = null; }
  queryPersistence?.setConnection(currentOrigin);
  void resourceStream?.sync();
  if (previous !== currentOrigin) { compatibilityProbe = null; deviceAuth.cancel(previous); }
  if (previous && previous !== currentOrigin) {
    for (const window of windows.values()) window.webContents.send("oc:navigate", "/connect");
  }
  if (previous !== currentOrigin) log("host", { event: "connection", state: currentOrigin ? "connected" : "disconnected", server: currentOrigin });
  // Hosting serves the connected OC only; it stops with it and returns with it.
  if (previous !== currentOrigin) void hosting.connectionChanged().then(() => hosting.resume()).catch(() => {});
}

async function invoke(action, input = {}, operationId = operationContext.getStore() ?? null) {
  return runtimeOperations.run(action, async () => {
    const started = Date.now();
    log("host", { event: "runtime-start", command: action }, operationId);
    try {
      const command = testMode && process.env.OC_DESKTOP_TEST_RUNTIME
        ? {
          file: process.execPath,
          args: [process.env.OC_DESKTOP_TEST_RUNTIME],
          // Electron owns this standard variable. Keep it on the one child
          // that needs Node mode; never mutate the desktop process environment.
          env: { ...process.env, ELECTRON_RUN_AS_NODE: "1" },
        }
        : runtimeCommand({
          packaged: app.isPackaged, resourcesPath: process.resourcesPath,
          python: app.isPackaged ? undefined : process.env.OC_DESKTOP_PYTHON || "python3",
        });
      const result = await invokeRuntime(command, {
        action, input, stateRoot: testMode ? path.join(app.getPath("userData"), "connection") : data.root,
      });
      if (result.state) rememberState(result.state);
      else if ("phase" in result) rememberState(result);
      notify("oc:connection-state", lastState);
      log("host", { event: "runtime-end", command: action, durationMs: Date.now() - started }, operationId);
      return result;
    } catch (error) {
      log("error", { event: "runtime-failed", command: action, error: error.name, durationMs: Date.now() - started }, operationId);
      throw error;
    }
  });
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
  fetch: dataFetch,
  openBrowser: (url) => shell.openExternal(url),
  log: (entry) => log("host", entry),
  onChange: (state) => {
    log("host", { event: "auth", phase: state.phase });
    if (state.origin && state.origin !== currentOrigin) return;
    if ((state.phase === "signed_out" && queryPersistence?.state.identity)
        || (state.phase === "signed_in" && queryPersistence?.state.identity
          && queryPersistence.state.identity.account !== state.account)) queryPersistence?.clear();
    notify("oc:auth-state", state);
    void resourceStream?.sync();
    if (state.phase !== "waiting") void hosting.connectionChanged().then(() => hosting.resume()).catch(() => {});
  },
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
      const response = await dataFetch(`${origin}/v1/me`, {
        headers: { accept: "application/json", authorization: `Bearer ${saved.token}` }, redirect: "manual",
      });
      const probe = response.ok ? await response.json() : null;
      if (probe && probe.authed === false) deviceAuth.forget(origin, saved.token);
    } catch { /* unreachable: keep the sign-in */ }
  },
});

const diagnosticApiRequest = createDiagnosticRequest({ request: apiProxy, log });

/** One request to the connected OC as this device, made by the native host itself. */
async function ownRequest(pathname, method, body) {
  const response = await apiProxy(apiRequest({
    path: pathname, method,
    headers: { "content-type": "application/json", "x-request-id": require("node:crypto").randomUUID() },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  }));
  if (response.status < 200 || response.status >= 300) throw new Error(`OC answered ${response.status}`);
  return response.body ? JSON.parse(response.body) : {};
}

// Hosting Agents on this computer. The one-time code that registers this
// computer, and the hosting credential it buys, never leave this process and
// the bundled component.
const hosting = createHosting({
  command: hostingCommand({ packaged: app.isPackaged, resourcesPath: process.resourcesPath }),
  stateRoot: testMode ? path.join(app.getPath("userData"), "connection") : data.root,
  getConnection: () => (currentOrigin
    ? { origin: currentOrigin, signedIn: Boolean(credentials.get(currentOrigin)?.token) } : null),
  requestToken: async () => (await ownRequest("/v1/account/hosting/registrations", "POST", {})).token,
  removeMachine: async (machine) => {
    const answer = await ownRequest("/v1/work/machines/remove", "POST", { machine });
    for (const label of Array.isArray(answer.credential_labels) ? answer.credential_labels.slice(0, 16) : []) {
      if (typeof label === "string") await ownRequest(`/v1/account/hands/hand/${encodeURIComponent(label)}`, "DELETE").catch(() => {});
    }
  },
  onChange: (state) => notify("oc:hosting-state", state),
  log: (entry) => log("host", entry),
  // The bundled ACP adapters run on this executable as Node (ELECTRON_RUN_AS_NODE).
  nodePath: process.execPath,
  // An Agent's login runs in the person's own terminal; OC never sees vendor credentials.
  openTerminal: async (argv) => {
    const launch = terminalLaunch(argv, { platform: process.platform, which: whichExecutable });
    if (!launch) throw Object.assign(new Error("no terminal"), { code: "terminal_failed" });
    await new Promise((resolve, reject) => {
      const child = require("node:child_process").spawn(launch.file, launch.args, {
        detached: true, stdio: "ignore", windowsHide: false, shell: false,
      });
      child.once("error", reject);
      child.once("spawn", () => { child.unref(); resolve(); });
    });
  },
  // 开机后自动托管: the system starts OC when the person signs in; hosting left on resumes.
  setAutostart: async (enabled) => {
    if (process.platform === "linux") linuxAutostart({ enabled, executable: process.execPath });
    else app.setLoginItemSettings({ openAtLogin: enabled, openAsHidden: enabled });
  },
});

/** The first match for *name* on PATH, or null (used to find a terminal on Linux). */
function whichExecutable(name) {
  for (const folder of String(process.env.PATH || "").split(path.delimiter)) {
    if (!folder) continue;
    const candidate = path.join(folder, name);
    try { fs.accessSync(candidate, fs.constants.X_OK); return candidate; } catch { /* keep looking */ }
  }
  return null;
}

function compatibility(force = false) {
  const origin = currentOrigin;
  if (!origin) return Promise.resolve({ compatible: false, reason: "not_connected" });
  if (!force && compatibilityProbe?.origin === origin && Date.now() - compatibilityProbe.at < 15_000) return compatibilityProbe.promise;
  const probe = { origin, at: Date.now(), promise: null };
  probe.promise = (async () => {
    try {
      const response = await dataFetch(`${origin}/v1/server-info`, {
        headers: { accept: "application/json" }, redirect: "manual", signal: AbortSignal.timeout(15_000),
      });
      if (origin !== currentOrigin) return { compatible: false, reason: "connection_changed" };
      if (!response.ok) return { compatible: false, reason: "server_info_unavailable" };
      const result = serverCompatibility(await response.json());
      if (!result.compatible && queryPersistence?.state.identity) queryPersistence.clear();
      return result;
    } catch { return { compatible: false, reason: "unreachable" }; }
  })().then((result) => {
    if (!result.compatible && compatibilityProbe === probe) compatibilityProbe = null;
    return result;
  });
  compatibilityProbe = probe;
  return probe.promise;
}

async function officialOrigin() {
  try {
    const config = await invoke("account-service");
    if (config.available && config.officialOrigin) return endpoint(config.officialOrigin);
  } catch { /* Fall back to the origin this build was released with. */ }
  return endpoint(require("./package.json").ocOfficialHome);
}

async function openAccount(intent = null) {
  const origin = await officialOrigin();
  if (!testMode && new URL(origin).protocol !== "https:") throw new Error("官方账户入口必须使用 HTTPS。");
  // The account page is only a place to choose. What it sends back is an
  // address, never a sign-in: this device is authorized by that OC afterwards.
  await shell.openExternal(intent === "connect" ? `${origin}/account?intent=connect` : `${origin}/account`);
  if (intent === "connect") connectChoiceUntil = Date.now() + CONNECT_CHOICE_MS;
  return { opened: true };
}

function load(route, window = activeWindow()) {
  if (!window) throw new Error("没有可用的 OC 窗口。");
  log("navigation", { event: "navigate", from: window.webContents.getURL().replace(APP_ORIGIN, ""), to: route });
  return window.loadURL(`${APP_ORIGIN}${route}`);
}

function navigate(route) {
  const window = activeWindow();
  if (window) window.webContents.send("oc:navigate", workspaceRoute(route, { connection: true }));
}

async function exportDiagnostics() {
  const window = activeWindow();
  const result = await dialog.showSaveDialog(window, {
    title: "导出诊断日志", defaultPath: `OC-diagnostics-${new Date().toISOString().slice(0, 10)}.jsonl.gz`,
    filters: [{ name: "诊断日志", extensions: ["gz"] }],
  });
  if (result.canceled || !result.filePath) return false;
  await fs.promises.writeFile(result.filePath, diagnostics.export(), { mode: 0o600 });
  return true;
}

async function handleAppLink(raw) {
  const window = activeWindow();
  const link = appLink(raw);
  if (!window || window.isDestroyed()) { pendingAppLink = raw; return { opened: false }; }
  resumeWindow();
  if (link.action === "account") return openAccount();
  if (link.action === "connection") { navigate("/connect"); return { opened: true }; }
  if (link.action === "import-share") {
    connectChoiceUntil = 0;
    chosenOc = null;
    const query = new URLSearchParams({
      share: link.shareId, share_instance: link.instanceId,
      ...(link.origin ? { endpoint: link.origin } : {}),
    });
    log("host", { event: "app-link", action: "import-share" });
    navigate(`/connect?${query}`);
    return { opened: true };
  }
  if (link.action === "connect") {
    // The link names an address and nothing else. It is followed without a
    // second question only when this person asked for it here moments ago and
    // nothing is connected yet; otherwise the target is shown for them to submit.
    const chosen = Date.now() < connectChoiceUntil && !lastState.mode;
    connectChoiceUntil = 0;
    // Kept here, not in the address the page is given: a restored window or a
    // crafted link can never claim to have been chosen.
    chosenOc = chosen ? { origin: link.origin, until: Date.now() + 60_000 } : null;
    log("host", { event: "app-link", action: chosen ? "connect-chosen" : "connect" });
    navigate(`/connect?endpoint=${encodeURIComponent(link.origin)}`);
    return { opened: true };
  }
  return { opened: true };
}

/**
 * Open the claim page of the OC on this computer. The address is the one that
 * OC's own runtime reported, checked again for its exact shape; the interface
 * supplies nothing, so this needs no "open this page?" question.
 */
async function openOwnerClaim() {
  const raw = lastState.mode === "create" && lastState.phase === "authorization-required"
    ? lastState.authorization?.verificationUrl : null;
  if (typeof raw !== "string") throw new Error("这个 OC 当前没有等待认领的页面。");
  const url = new URL(externalUrl(raw));
  if ((!testMode && url.protocol !== "https:") || !["/account", "/console"].includes(url.pathname) || url.search
      || !/^#claim=[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}$/.test(url.hash)) {
    throw new Error("认领页面的地址不符合预期，没有打开。");
  }
  await shell.openExternal(url.href);
  return { opened: true };
}

async function confirmExternal(raw) {
  const window = activeWindow();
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
  const window = activeWindow();
  if (!window) {
    void createProductWindow("/cockpit").catch((error) => dialog.showErrorBox("无法打开窗口", error.message));
    return;
  }
  showHidden(windows.values());
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
}

/** 连接: a connected computer shows it inside the workspace; otherwise the first-run screen. */
function showConnection() {
  resumeWindow();
  navigate(lastState.mode ? "/cockpit?v=connection" : "/connect");
}

/**
 * 检查 OC 应用更新: the page's own command, so it opens 应用设置 › 关于与更新 in the
 * Workspace, or the same updater on the first-run screen before this computer is connected.
 */
function showUpdates() {
  resumeWindow();
  const target = activeWindow();
  if (target && windowCommands.get(target.id)?.some((candidate) => candidate.id === "app.update" && candidate.enabled)) {
    target.webContents.send("oc:command", "app.update");
  } else navigate("/cockpit?v=settings&settings_view=updates");
}

function background() {
  if (process.platform === "darwin") {
    // The Dock icon is the way back; macOS needs no tray icon for a running application.
    for (const window of windows.values()) hideWindow(window);
    showIdleMenu();
    return;
  }
  if (!tray) {
    const icon = nativeImage.createFromPath(iconPath);
    if (icon.isEmpty()) throw new Error("OC 应用图标缺失，请修复安装。");
    tray = new Tray(icon.resize({ width: 16, height: 16 }));
    tray.setToolTip("OC 正在后台运行");
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: "打开 OC", click: resumeWindow },
      { label: "连接", click: showConnection },
      { label: "检查 OC 应用更新…", click: showUpdates },
      { label: "退出 OC 应用…", click: () => { void quitApplication(); } },
    ]));
    tray.on("click", resumeWindow);
  }
  activeWindow()?.hide();
}

function displayAreas() {
  const primary = screen.getPrimaryDisplay();
  return [primary.workArea, ...screen.getAllDisplays().filter((display) => display.id !== primary.id).map((display) => display.workArea)];
}

/** The palette colours a page last sent; a new window opens in them. */
let lastWindowColors = DEFAULT_WINDOW_COLORS;

async function createProductWindow(route, restored = null) {
  const bounds = visibleBounds(restored?.bounds, displayAreas());
  const window = new BrowserWindow({
    ...bounds, minWidth: Math.min(900, bounds.width), minHeight: Math.min(640, bounds.height),
    title: "OC", icon: iconPath, backgroundColor: windowColorOptions(lastWindowColors).backgroundColor,
    ...(process.platform === "win32" ? {
      titleBarStyle: "hidden",
      titleBarOverlay: { ...windowColorOptions(lastWindowColors, process.platform).titleBarOverlay, height: titleBarOverlayHeight(route) },
      autoHideMenuBar: true,
    } : macWindowOptions(route)),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"), nodeIntegration: false,
      contextIsolation: true, sandbox: true, webSecurity: true,
    },
  });
  const id = window.id;
  windows.set(id, window);
  windowIds.set(window, restored?.id ?? require("node:crypto").randomUUID());
  focusedWindow = window;
  const contents = window.webContents;
  followHeader(window);
  reportFullScreen(window);
  log("lifecycle", { event: "window-open" });
  contents.on("render-process-gone", () => log("error", { event: "renderer-gone" }));
  contents.on("will-navigate", (event, raw) => {
    let target;
    try { target = new URL(raw); } catch { event.preventDefault(); return; }
    if (isAppUrl(target) && ["/cockpit", "/connect"].includes(target.pathname)) return;
    event.preventDefault();
    void windowContext.run(window, () => openLink(raw)).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
  });
  contents.on("will-redirect", (event, raw) => {
    if (!isAppUrl(raw)) event.preventDefault();
  });
  contents.on("will-attach-webview", (event) => event.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    if (isAppUrl(url) && new URL(url).pathname === "/cockpit") {
      void createProductWindow(workspaceRoute(url)).catch((error) => dialog.showErrorBox("无法打开窗口", error.message));
    } else {
      void windowContext.run(window, () => openLink(url)).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
    }
    return { action: "deny" };
  });
  contents.session.setPermissionRequestHandler((_contents, permission, callback) => callback(permission === "clipboard-sanitized-write"));
  contents.session.setPermissionCheckHandler((_contents, permission) => permission === "clipboard-sanitized-write");
  contents.on("did-navigate-in-page", scheduleWindowSave);
  for (const event of ["resize", "move", "maximize", "unmaximize"]) window.on(event, scheduleWindowSave);
  window.on("focus", () => { focusedWindow = window; showCommandMenu(window); });
  // macOS: a window coming back from the Dock gets its menus back even if the
  // system reports no separate focus change for it.
  if (process.platform === "darwin") window.on("show", () => { showCommandMenu(window); });
  window.on("close", (event) => {
    void windowContext.run(window, () => closeWindow(event));
  });
  window.on("closed", () => {
    const pendingQuit = pendingQuitPrompts.get(window.id);
    if (pendingQuit) { pendingQuitPrompts.delete(window.id); pendingQuit.finish("cancel"); }
    windows.delete(id);
    windowCommands.delete(id);
    if (focusedWindow === window) focusedWindow = null;
    log("lifecycle", { event: "window-close" });
    if (!quitting) saveWindows();
  });
  await load(workspaceRoute(route, { connection: true }), window);
  if (restored?.maximized) window.maximize();
  saveWindows();
  return window;
}

async function quitApplication() {
  const window = activeWindow();
  if (!window) { quitting = true; saveWindows(); app.quit(); return; }
  await windowContext.run(window, () => closeWindow({ preventDefault() {} }, true));
}

function productQuitPrompt(window, prompt) {
  if (!windowCommands.has(window.id) || window.isDestroyed()) return null;
  const existing = pendingQuitPrompts.get(window.id);
  if (existing) { presentForDialog(window); return existing.promise; }
  const requestId = `quit_${Date.now().toString(36)}_${window.id}`;
  let finish;
  const promise = new Promise((resolve) => { finish = resolve; });
  pendingQuitPrompts.set(window.id, { requestId, promise, finish, actions: new Set(prompt.actions.map((action) => action.id)) });
  presentForDialog(window);
  window.webContents.send("oc:quit-request", { requestId, ...prompt });
  return promise;
}

function answerProductQuit(window, requestId, response) {
  const pending = pendingQuitPrompts.get(window.id);
  if (!pending || pending.requestId !== requestId || !pending.actions.has(response)) {
    throw new TypeError("退出确认已经失效，请重新操作。");
  }
  pendingQuitPrompts.delete(window.id);
  pending.finish(response);
}

async function closeWindow(event, all = false) {
  const window = activeWindow();
  const ask = (options) => { presentForDialog(window); return dialog.showMessageBox(window, options); };
  if (quitting || (testMode && process.env.OC_DESKTOP_TEST_CLOSE !== "1")) return;
  const intent = closeIntent({ all, windowCount: windows.size });
  if (intent === "close") return;
  event.preventDefault();
  if (intent === "hide") { hideToDock(window); return; }
  if (runtimeOperations.busy) { await ask({ message: "OC 操作仍在进行，请完成后再退出。" }); return; }
  if (hosting.state().running) {
    // Closing the window is not a wish to stop hosting: OC stays in the tray.
    if (!all) { try { background(); } catch (error) { dialog.showErrorBox("无法转入后台", error.message); } return; }
    const productResponse = productQuitPrompt(window, {
      title: "退出 OC 会停止这台电脑的托管",
      body: "正在做的任务会安全交回 OC，之后可以由别的电脑或你自己继续。",
      consequence: "这台电脑上的 Agent 会断开，托管和自动执行会停止；下次打开 OC 后托管才会恢复。",
      actions: [{ id: "cancel", label: "取消" }, { id: "quit", label: "停止托管并退出", tone: "danger" }],
    });
    if (productResponse) { if (await productResponse !== "quit") return; }
    else {
      const { response } = await ask({
        type: "question", buttons: ["取消", "停止托管并退出"], defaultId: 0, cancelId: 0,
        message: "退出 OC 会停止这台电脑的托管",
        detail: "正在做的任务会交回 OC，之后可以由别的电脑或你自己继续。下次打开 OC 时托管会自动恢复。",
      });
      if (response !== 1) return;
    }
    await hosting.shutdown();
  }
  if (!lastState.mode || lastState.viewerOnly) {
    if (!all && lastState.mode && desktopSettings?.state.notifications) {
      const productResponse = productQuitPrompt(window, {
        title: "关闭 OC",
        body: "留在后台可以继续接收需要你处理的消息；点击系统通知或使用全局快捷键可重新打开。",
        consequence: "完全退出后，这台电脑上的 Agent 会断开，托管和自动执行会停止；重新打开 OC 后才能继续。",
        actions: [
          { id: "cancel", label: "取消" },
          { id: "background", label: "继续接收通知", tone: "primary" },
          { id: "quit", label: "退出 OC", tone: "danger" },
        ],
      });
      let choice;
      if (productResponse) choice = await productResponse;
      else {
        const { response } = await ask({
          type: "question", buttons: ["取消", "继续接收通知", "退出 OC"], defaultId: 0, cancelId: 0,
          message: "关闭 OC", detail: "留在后台可以继续接收需要你处理的消息，点击系统通知或使用全局快捷键可重新打开。",
        });
        choice = ["cancel", "background", "quit"][response] ?? "cancel";
      }
      if (choice === "background") { try { background(); } catch (error) { dialog.showErrorBox("无法转入后台", error.message); } return; }
      if (choice !== "quit") return;
    }
    quitting = true;
    saveWindows();
    tray?.destroy();
    app.quit();
    return;
  }
  try { await invoke("status"); }
  catch (error) {
    const { response } = await ask({
      type: "warning", buttons: ["取消", "仅退出界面"], defaultId: 0, cancelId: 0,
      message: "无法确认本机运行状态", detail: `${error.message}\n仅退出界面不会停止本机服务。`,
    });
    if (response === 1) { quitting = true; saveWindows(); app.quit(); }
    return;
  }
  if (lastState.mode !== "create") {
    const { response } = await ask({
      type: "warning", buttons: ["取消", "仅退出界面"], defaultId: 0, cancelId: 0,
      message: "保留旧版 Agent 接入",
      detail: "旧版桌面认领的 Agent 授权和运行组件将保留。退出界面不会停止它们；清理请使用原有明确退出流程。",
    });
    if (response === 1) { quitting = true; saveWindows(); tray?.destroy(); app.quit(); }
    return;
  }
  const { response } = await ask({
    type: "question", buttons: ["取消", "继续后台运行", "停止本机运行并退出"],
    defaultId: 0, cancelId: 0, message: "关闭 OC",
    detail: "停止这台电脑上的主机后，已连接设备将暂时不可达。Agent 独立运行组件不随界面退出停止，项目不会删除。",
  });
  if (response === 1) { try { background(); } catch (error) { dialog.showErrorBox("无法转入后台", error.message); } return; }
  if (response !== 2) return;
  try {
    await invoke("stop");
    quitting = true;
    saveWindows();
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
    else resumeWindow();
  });
  app.on("open-url", (event, url) => {
    event.preventDefault();
    void handleAppLink(url).catch((error) => dialog.showErrorBox("无效的应用链接", error.message));
  });
  app.on("activate", () => { if (interfaceReady) resumeWindow(); });
  app.on("before-quit", (event) => {
    if (quitting || testMode) { quitting = true; saveWindows(); return; }
    event.preventDefault();
    void quitApplication();
  });
  app.whenReady().then(async () => {
    queryPersistence = await createQueryPersistence({
      directory: path.join(app.getPath("userData"), "query-cache"),
      getSession: (origin) => credentials.get(origin),
      onChange: (event, source) => {
        void resourceStream?.sync();
        if (event.kind === "clear" || event.kind === "scope") messageNotifications?.reset();
        if (event.kind === "clear") windowState?.clearRoutes();
        if (event.identity) {
          if (windowIdentity && (windowIdentity.server !== event.identity.server || windowIdentity.account !== event.identity.account)) {
            windowState?.clearRoutes();
            for (const window of windows.values()) window.webContents.send("oc:navigate", "/cockpit");
          }
          windowIdentity = event.identity;
        }
        notify("oc:query-cache", event, event.kind === "update" ? source : null);
      },
      log,
    });
    const restored = queryPersistence.restore();
    windowIdentity = restored.identity;
    if (restored.client && restored.identity) currentOrigin = endpoint(restored.identity.server);
    desktopSettings = await createDesktopSettings({ file: path.join(app.getPath("userData"), "desktop-settings.json"), log });
    const updateRuntime = { invoke, getState: () => lastState, getOrigin: () => currentOrigin, settings: desktopSettings };
    if (desktopSettings.state.resumeOrigin) {
      try {
        await restoreUpdateRuntime(updateRuntime);
      } catch {
        updateResumeError = "更新后，这台电脑上的 OC 没有自动恢复。请到「连接」启动它。";
        log("error", { event: "native-update", error: "Error" });
      }
    }
    updaterService = createUpdater({
      updater: app.isPackaged ? require("electron-updater").autoUpdater : null,
      // Private previews use the release-signed transactional updater below.
      // electron-updater is enabled only once a
      // signed stable release also publishes its standard latest.yml feed.
      packaged: app.isPackaged && packageMetadata.ocReleaseChannel === "stable",
      origin: packageMetadata.ocUpdateOrigin,
      changed: () => publishAppUpdate(), log,
      beforeInstall: async () => {
        await prepareUpdateRuntime(updateRuntime);
        saveWindows();
      },
    });
    updaterLifecycle?.on("before-quit-for-update", () => { quitting = true; saveWindows(); });
    updaterService.schedule();
    globalKey = createGlobalShortcut({ globalShortcut, resume: resumeWindow, log });
    globalKey.register(desktopSettings.state.shortcut);
    if (process.platform === "win32") app.setAppUserModelId(packageMetadata.ocAppId);
    messageNotifications = createDesktopNotifications({
      Notification, getScope: notificationScope,
      enabled: () => desktopSettings.state.notifications,
      isForeground: () => [...windows.values()].some((window) => !window.isDestroyed() && window.isFocused() && window.isVisible() && !window.isMinimized()),
      readMessage: async (id, scope) => {
        if (!sameNotificationScope(scope)) throw new Error("Notification scope changed");
        const response = await operationContext.run(null, () => diagnosticApiRequest(apiRequest({
          path: `/v1/messages/${id}`, method: "GET", headers: { "x-request-id": require("node:crypto").randomUUID() },
        })));
        if (!sameNotificationScope(scope) || response.status !== 200 || response.bodyEncoding || response.body.length > 512 * 1024) {
          throw new Error("Message notification could not be read");
        }
        return JSON.parse(response.body);
      },
      open: openNotification,
      onError: (message) => { notificationError = message; desktopChanged(); },
      log: (type, content) => log(type, content, null),
    });
    resourceStream = await createResourceStream({
      fetch: dataFetch,
      log,
      getConnection: async () => {
        const origin = currentOrigin;
        const cache = queryPersistence.state;
        if (!origin || !cache.identity || cache.identity.server !== origin) return null;
        const saved = credentials.get(origin);
        if (!saved?.token || saved.account !== cache.identity.account) return null;
        if (!(await compatibility()).compatible || origin !== currentOrigin
          || cache.epoch !== queryPersistence.state.epoch) return null;
        return { origin, token: saved.token, epoch: cache.epoch };
      },
      onNotice: (event) => {
        if (event.epoch !== queryPersistence.state.epoch) return;
        if (event.type === "identity" || (event.type === "change" && event.change.resource === "account")) {
          queryPersistence.clear();
          return;
        }
        notify("oc:resource-stream", event);
        messageNotifications.change(event);
      },
      onUnauthorized: async (origin, token) => {
        if (origin !== currentOrigin || credentials.get(origin)?.token !== token) return;
        const response = await dataFetch(`${origin}/v1/me`, {
          headers: { accept: "application/json", authorization: `Bearer ${token}` },
          credentials: "omit", redirect: "manual", signal: AbortSignal.timeout(10_000),
        });
        if (response.ok && (await response.json()).authed === false) deviceAuth.forget(origin, token);
      },
    });
    void resourceStream.sync();
    app.on("will-quit", () => { void hosting.shutdown(); clearInterval(statusTimer); resourceStream.close(); globalKey.close(); messageNotifications.close(); updaterService?.close(); });
    windowState = await createWindowState({ file: path.join(app.getPath("userData"), "workspace-windows.json"), log });
    serveApp(appRoot());
    if (process.platform === "darwin") {
      showIdleMenu();
      app.setAboutPanelOptions({ applicationName: packageMetadata.productName, applicationVersion: app.getVersion() });
      app.dock?.setMenu(Menu.buildFromTemplate(dockMenuTemplate({
        resume: resumeWindow, connection: showConnection, updates: showUpdates,
      })));
    } else Menu.setApplicationMenu(Menu.buildFromTemplate([{ label: "OC", submenu: [{ role: "quit" }] }]));
    handle("oc:invoke", async (event, value) => {
      authorize(event);
      const validated = request(value);
      const result = await invoke(validated.action, validated.input);
      if (validated.action === "disconnect-view" || (validated.action === "prepare-uninstall" && result.safeToUninstall)) {
        notify("oc:auth-state", deviceAuth.state(null));
      }
      return result;
    });
    handle("oc:diagnostics", async (event, value) => {
      authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value)) throw new TypeError("无效的诊断操作。");
      if (value.action === "append") {
        diagnostics.append(value.entry);
        return;
      }
      if (value.action === "read") return diagnostics.read(value.operationId ?? null);
      if (value.action === "enabled") return diagnostics.setEnabled(value.enabled);
      if (value.action === "clear") return diagnostics.clear();
      if (value.action === "export") return exportDiagnostics();
      throw new TypeError("不支持的诊断操作。");
    });
    handle("oc:api", async (event, value) => {
      authorize(event);
      const validated = apiRequest(value);
      const epoch = queryPersistence.state.epoch;
      const origin = currentOrigin;
      if (!["GET", "HEAD"].includes(validated.method)) {
        const info = await compatibility();
        if (!info.compatible) {
          log("error", { event: "request-blocked", method: validated.method, path: validated.path, status: 426,
            requestId: validated.headers["x-request-id"], stage: "compatibility" }, validated.operationId ?? null);
          return { status: 426, headers: { "content-type": "application/json", "x-oc-local-error": "server_incompatible" }, body: JSON.stringify({ error: "server_incompatible" }) };
        }
        if (epoch !== queryPersistence.state.epoch || origin !== currentOrigin) {
          return changedConnectionResponse();
        }
      }
      const response = await operationContext.run(validated.operationId ?? null, () => diagnosticApiRequest(validated));
      if (epoch !== queryPersistence.state.epoch || origin !== currentOrigin) {
        log("error", { event: "scope-changed" }, validated.operationId ?? null);
        return changedConnectionResponse();
      }
      if (validated.path.split("?", 1)[0] === "/v1/me" && response.status === 200) {
        const probe = JSON.parse(response.body);
        const actor = probe.principal;
        if (origin && actor && typeof actor.id === "string") {
          const saved = credentials.get(origin);
          if (saved && saved.account !== actor.id) credentials.set(origin, { ...saved, account: actor.id });
          queryPersistence.confirm({
            server: origin, account: actor.id,
            revision: `${actor.kind ?? "account"}:${actor.permission_revision ?? 0}:${actor.access_revision ?? 0}`,
          });
        } else if (origin && probe.login_required === false) {
          queryPersistence.confirm({ server: origin, account: "public", revision: "0" });
        } else if (queryPersistence.state.identity) queryPersistence.clear();
      }
      return response;
    });
    handle("oc:query-cache", async (event, value) => {
      authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value)) throw new TypeError("缓存请求无效。");
      if (value.action === "restore") return queryPersistence.restore();
      if (value.action === "persist") return queryPersistence.persist(value.client, value.epoch, event.sender.id);
      if (value.action === "clear") { queryPersistence.clear(); return; }
      throw new TypeError("不支持的缓存操作。");
    });
    handle("oc:compatibility", async (event) => { authorize(event); return compatibility(); });
    handle("oc:clipboard", async (event, value) => {
      authorize(event);
      return writeClipboard(clipboard, value);
    });
    handle("oc:desktop", async (event, value) => {
      authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value) || typeof value.action !== "string"
        || Object.keys(value).some((key) => !["action", "input"].includes(key))
        || Object.keys(value).length !== (value.action === "configure" ? 2 : 1)) throw new TypeError("桌面操作无效。");
      if (value.action === "state") return desktopStatus();
      if (value.action === "configure") {
        const input = value.input;
        if (!input || typeof input !== "object" || Array.isArray(input) || Object.keys(input).length === 0
          || Object.keys(input).some((key) => !["notifications", "shortcut", "autostart"].includes(key))
          || (Object.hasOwn(input, "notifications") && typeof input.notifications !== "boolean")
          || (Object.hasOwn(input, "autostart") && typeof input.autostart !== "boolean")) throw new TypeError("桌面设置无效。");
        const saved = Object.fromEntries(Object.entries(input).filter(([key]) => key !== "autostart"));
        if (Object.hasOwn(input, "shortcut")) {
          const result = globalKey.register(input.shortcut, () => desktopSettings.save(saved));
          if (result.error) { desktopChanged(); throw new Error(result.error); }
        } else if (Object.keys(saved).length) desktopSettings.save(saved);
        if (Object.hasOwn(input, "autostart")) configureLoginItem(input.autostart);
        if (!desktopSettings.state.notifications) messageNotifications.reset();
        notificationError = null; desktopChanged(); return desktopStatus();
      }
      if (value.action === "notify") {
        if (!Notification.isSupported() || !desktopSettings.state.notifications) return { shown: false };
        const notification = new Notification({ title: "OC · 系统通知已开启", body: "需要你处理的消息会在这里提示，不显示正文。" });
        notification.on("click", resumeWindow);
        notification.on("failed", () => { notificationError = "系统通知未能显示，请检查系统的通知设置。"; desktopChanged(); });
        notification.show();
        log("host", { event: "native-notification", state: "connected" });
        return { shown: true };
      }
      // Updating this application is `oc:update`, one updater for every release channel.
      throw new TypeError("桌面操作无效。");
    });
    handle("oc:update", async (event, value) => {
      const window = authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value)
          || !["status", "check", "download", "install"].includes(value.action)
          || Object.keys(value).some((key) => key !== "action")) {
        throw new Error("不支持的更新操作。");
      }
      if (Object.keys(value).length !== 1) throw new Error("更新操作包含多余字段。");
      if (value.action === "status") return appUpdates.status();
      if (value.action === "check") return appUpdates.check();
      if (value.action === "download") return appUpdates.download();

      // The main process asks; the page cannot install without this answer.
      const confirmation = installConfirmation({
        local: lastState?.mode === "create",
        host: (() => { try { return currentOrigin ? new URL(currentOrigin).host : null; } catch { return null; } })(),
      });
      const { response } = await dialog.showMessageBox(window, {
        type: "question", buttons: ["取消", confirmation.confirm], defaultId: 1, cancelId: 0,
        message: confirmation.message, detail: confirmation.detail,
      });
      if (response !== 1) return appUpdates.status();
      if (appUpdates.channel() === "stable") {
        await updaterService.install();
        return appUpdates.status();
      }
      const plan = await desktopUpdater.installPlan({
        resourcesPath: process.resourcesPath, installDirectory: path.dirname(process.execPath),
        stateRoot: data.root, executablePath: process.execPath,
        parentPid: process.pid, receiptPath: path.join(app.getPath("userData"), "updates", "last-update.json"),
        customStateRoot: data.custom,
      });
      try { await launchUpdateWorker(plan); }
      catch (error) {
        desktopUpdater.set({ phase: "error", error: error.message });
        throw error;
      }
      // Windows reaches here only after authenticated handoff; macOS keeps its
      // established external transaction worker. In either case there must be
      // no fallible local-runtime step between worker launch and exit. The
      // worker alone stops a local center after this process has gone; a joined
      // Client has no product runtime to mutate.
      desktopUpdater.set({ phase: "installing", error: null });
      quitting = true;
      saveWindows();
      tray?.destroy();
      app.quit();
      return desktopUpdater.status();
    });
    handle("oc:auth", async (event, action) => {
      authorize(event);
      if (!["status", "signin", "reopen", "cancel", "signout"].includes(action)) throw new Error("不支持的登录操作。");
      if (action === "cancel") return deviceAuth.cancel(currentOrigin);
      if (!currentOrigin) return { phase: "signed_out", origin: null };
      if (action === "status") return deviceAuth.state(currentOrigin);
      if (action === "reopen") return deviceAuth.reopen(currentOrigin);
      if (action === "signout") { await deviceAuth.signOut(currentOrigin); return deviceAuth.state(currentOrigin); }
      // Only a completed exchange whose credential was sealed returns signed_in.
      try { return await deviceAuth.begin(currentOrigin); }
      catch (error) { return { ...deviceAuth.state(currentOrigin), error: error.message }; }
    });
    handle("oc:hosting", async (event, value) => {
      const window = authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value) || typeof value.action !== "string"
          || Object.keys(value).some((key) => !["action", "input"].includes(key))) throw new TypeError("托管操作无效。");
      const input = value.input;
      // A failure is the answer: its closed code travels in the state, never an exception text.
      const attempt = async (task) => {
        try { return await task(); }
        catch (error) { return { ...hosting.state(), error: typeof error?.code === "string" ? error.code : "component_failed" }; }
      };
      if (value.action === "state") return attempt(() => hosting.refresh());
      if (value.action === "enable") return attempt(() => hosting.enable());
      if (value.action === "disable") return attempt(() => hosting.disable());
      if (value.action === "remove") return attempt(() => hosting.remove());
      if (value.action === "detect-agents") return attempt(() => hosting.detectAgents());
      if (value.action === "open-login") return attempt(() => hosting.openLogin(input));
      if (value.action === "configure") return attempt(() => hosting.configure(input));
      if (value.action === "remove-project") return attempt(() => hosting.removeProject(input));
      if (value.action === "add-project") {
        if (typeof input !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(input)) throw new TypeError("托管操作无效。");
        // The folder is chosen in the system's own picker; the page never names a path.
        const chosen = await dialog.showOpenDialog(window, {
          title: `选择项目 ${input} 在这台电脑上的文件夹`, properties: ["openDirectory"],
        });
        if (chosen.canceled || !chosen.filePaths[0]) return hosting.state();
        return attempt(() => hosting.addProject(input, chosen.filePaths[0]));
      }
      throw new TypeError("托管操作无效。");
    });
    handle("oc:account", async (event, value) => {
      authorize(event);
      if (value !== undefined && value !== null && value !== "connect") throw new Error("不支持的账户入口。");
      return openAccount(value ?? null);
    });
    handle("oc:owner-claim", async (event) => { authorize(event); return openOwnerClaim(); });
    handle("oc:chosen-oc", async (event) => {
      authorize(event);
      const chosen = chosenOc;
      chosenOc = null;
      return { origin: chosen && Date.now() < chosen.until && !lastState.mode ? chosen.origin : null };
    });
    handle("oc:resource-stream", async () => resourceStream.state);
    handle("oc:commands", async (event, value) => {
      const window = authorize(event);
      if (!value || typeof value !== "object" || Array.isArray(value)) throw new TypeError("命令请求无效。");
      if (value.action === "publish") {
        windowCommands.set(window.id, commandMetadata(value.commands));
        if (window === activeWindow()) showCommandMenu(window);
      } else if (value.action === "invoke") await invokeHostCommand(value.id, window);
      else if (value.action === "quit-response") answerProductQuit(window, value.requestId, value.response);
      else throw new TypeError("命令请求无效。");
    });
    handle("oc:window", async (_event, value) => {
      if (!currentOrigin) throw new Error("请先选择要连接的 OC。");
      const window = await createProductWindow(workspaceRoute(value));
      return { opened: true, id: windowIds.get(window) };
    });
    handle("oc:window-state", async (event) => ({ fullScreen: authorize(event).isFullScreen() }));
    handle("oc:window-colors", async (event, value) => {
      const window = authorize(event);
      const colors = windowColors(value);
      if (!colors) return { applied: false };
      lastWindowColors = colors;
      applyWindowColors(window, colors);
      return { applied: true };
    });
    handle("oc:menu", async (event) => {
      const window = authorize(event);
      const menu = Menu.getApplicationMenu();
      if (!menu) throw new Error("应用菜单尚未就绪。");
      menu.popup({ window });
      return { opened: true };
    });
    handle("oc:external", async (event, value) => { authorize(event); return confirmExternal(value); });
    handle("oc:open-path", async (event, value) => {
      authorize(event);
      const target = openPathRequest(value, currentOrigin);
      const result = await shell.openPath(target);
      return { opened: result === "" };
    });

    interfaceReady = true;
    const savedWindows = windowState.restore(restored.identity, displayAreas());
    const defaultRoute = restored.client ? "/cockpit" : "/connect?auto=1";
    if (savedWindows.length) {
      for (const record of savedWindows) {
        const sameAccount = windowIdentity?.server === restored.identity?.server && windowIdentity?.account === restored.identity?.account;
        await createProductWindow(sameAccount ? record.route ?? defaultRoute : "/cockpit", record);
      }
    } else await createProductWindow(defaultRoute);
    if (wasOpenedAtLogin()) {
      background();
      for (const window of windows.values()) window.hide();
    }
    if (restored.client) {
      void invoke("status").catch(() => {
        log("host", { event: "connection", state: "error", server: currentOrigin });
      });
    }
    // Hosting the person left on comes back with the application.
    void hosting.resume().catch(() => {});
    if (appUpdates.channel() !== "stable" && desktopUpdater.status().phase !== "unsupported") {
      void desktopUpdater.check().catch(() => { /* The update panel reports a bounded error. */ });
    }
    const heartbeat = createConnectionHeartbeat({
      state: () => lastState, origin: () => currentOrigin, busy: () => runtimeOperations.busy,
      probe: (origin) => probeLive(dataFetch, origin), refresh: () => invoke("status"),
    });
    statusTimer = setInterval(() => {
      if (![...windows.values()].some((window) => window.isVisible()) || runtimeOperations.busy || !lastState.viewerOnly) return;
      void heartbeat().catch(() => {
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
