"use strict";

const { app, BrowserWindow, WebContentsView, Menu, Tray, nativeImage, ipcMain, dialog, shell, session } = require("electron");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { endpoint, externalUrl, request, trustedSender, productState } = require("./lib/policy.cjs");
const { invokeRuntime, runtimeCommand } = require("./lib/runtime.cjs");
const { createAccountAuth } = require("./lib/account-auth.cjs");
const { appLink } = require("./lib/app-link.cjs");
const { contentBounds, HEADER } = require("./lib/layout.cjs");
const { navigationState, navigateView } = require("./lib/view-navigation.cjs");

const documentPath = path.join(__dirname, "ui", "index.html");
const iconPath = path.join(__dirname, "assets", "oc.png");
const documentUrl = pathToFileURL(documentPath).href;
const testMode = !app.isPackaged && process.env.OC_DESKTOP_TEST === "1";
const data = productState(process.argv, app.getPath("home"));
if (data.custom) app.setPath("userData", path.join(data.root, "browser-profile"));
if (testMode && process.env.OC_DESKTOP_TEST_STATE) app.setPath("userData", process.env.OC_DESKTOP_TEST_STATE);
let window;
let workspace;
let accountView;
let workspaceOrigin;
let workspaceNeedsLoad = true;
let accountAuth;
let accountOrigin;
let tray;
let busy = false;
let runtimeIdle = Promise.resolve();
let quitting = false;
let surface = "connection";
let pendingAppLink = process.argv.find((argument) => argument.startsWith("contextoctopus:"));
let lastState = { mode: null, endpoint: null, phase: "unconfigured" };
let statusTimer;

function authorize(event) {
  if (!window || !trustedSender(event, window.webContents, documentUrl)) {
    throw new Error("只有 OC 本机界面可以执行此操作。");
  }
}

function notify(channel, value) {
  if (window && !window.isDestroyed()) window.webContents.send(channel, value);
}

async function invoke(action, input = {}) {
  if (busy) throw new Error("另一项 OC 操作仍在进行，请等待它结束后再检查状态。");
  busy = true;
  let resolveIdle;
  runtimeIdle = new Promise((resolve) => { resolveIdle = resolve; });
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
    if (result.state) lastState = result.state;
    else if ("phase" in result) lastState = result;
    notify("oc:connection-state", lastState);
    return result;
  } finally { busy = false; resolveIdle(); }
}

function layout() {
  if (!window || window.isDestroyed()) return;
  const [width, height] = window.getContentSize();
  const bounds = contentBounds(width, height);
  workspace?.setBounds(bounds);
  accountView?.setBounds(bounds);
}

function showSurface(next) {
  surface = next;
  workspace?.setVisible(next === "workspace");
  accountView?.setVisible(next === "account");
  layout();
  notify("oc:surface-state", { surface: next });
  notifyNavigation();
}

function activeContents() {
  return surface === "workspace" ? workspace?.webContents : surface === "account" ? accountView?.webContents : null;
}

function notifyNavigation() {
  const state = navigationState(activeContents());
  const menu = Menu.getApplicationMenu();
  for (const action of ["back", "forward", "reload"]) {
    const item = menu?.getMenuItemById(`workspace-${action}`);
    if (item) item.enabled = state[action];
  }
  notify("oc:history-state", state);
}

function destroyView(view) {
  if (!view) return;
  window.contentView.removeChildView(view);
  if (!view.webContents.isDestroyed()) view.webContents.close();
}

function remoteView(kind) {
  const view = new WebContentsView({
    webPreferences: {
      nodeIntegration: false, contextIsolation: true, sandbox: true,
      partition: "persist:oc-workspace", webSecurity: true, allowRunningInsecureContent: false,
    },
  });
  view.setVisible(false);
  window.contentView.addChildView(view);
  const contents = view.webContents;
  contents.on("did-navigate", notifyNavigation);
  contents.on("did-navigate-in-page", notifyNavigation);
  let launchingPrivateWorkspace = false;
  let privateOrigin = null;
  const unavailable = () => {
    if (kind === "workspace") workspaceNeedsLoad = true;
    showSurface("connection");
    notify("oc:surface-state", {
      surface: "connection",
      error: kind === "account" ? "账户页面暂不可达；私有 OC 和 Agent 授权没有改变。" : "Workspace 暂不可达；没有创建第二主脑。请检查连接后重试。",
    });
  };
  contents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  contents.session.setPermissionCheckHandler(() => false);
  contents.setWindowOpenHandler(({ url }) => {
    void openLink(url).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
    return { action: "deny" };
  });
  contents.on("will-attach-webview", (event) => event.preventDefault());
  const guard = (event, raw, _inPlace, isMainFrame = true) => {
    if (!isMainFrame) return;
    if (typeof raw === "string" && raw.startsWith("contextoctopus:")) {
      event.preventDefault();
      void handleAppLink(raw).catch((error) => dialog.showErrorBox("无法打开 OC", error.message));
      return;
    }
    try {
      const target = new URL(externalUrl(raw));
      if (kind === "account") {
        if (target.origin === accountOrigin && /^\/api\/home\/cockpits\/[^/]+\/open$/.test(target.pathname)) {
          launchingPrivateWorkspace = true;
        } else if (target.origin !== accountOrigin && launchingPrivateWorkspace) {
          privateOrigin = target.origin;
          launchingPrivateWorkspace = false;
        }
        if (target.origin !== accountOrigin && target.origin !== privateOrigin) {
          event.preventDefault();
          void confirmExternal(raw).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
          return;
        }
      }
      const origin = kind === "account" ? privateOrigin : workspaceOrigin;
      if (target.origin === origin && /^\/cockpit\/?$/.test(target.pathname)
        && target.searchParams.get("surface") !== "desktop") {
        event.preventDefault();
        target.searchParams.set("surface", "desktop");
        void contents.loadURL(target.href).catch((error) => {
          if (error.code !== "ERR_ABORTED") unavailable();
        });
      }
    }
    catch (error) { event.preventDefault(); dialog.showErrorBox("链接已阻止", error.message); }
  };
  contents.on("will-navigate", guard);
  contents.on("will-redirect", guard);
  contents.on("did-fail-load", (_event, code, _detail, _url, mainFrame) => {
    if (mainFrame && code !== -3) {
      unavailable();
    }
  });
  return view;
}

async function openWorkspace() {
  const state = await invoke("status");
  const current = state.state ?? state;
  if (!current.endpoint) throw new Error("请先启动或连接 OC。");
  const origin = endpoint(current.endpoint);
  if (workspaceOrigin !== origin) {
    destroyView(workspace);
    workspace = null;
  }
  if (!workspace) {
    workspace = remoteView("workspace");
    workspaceNeedsLoad = true;
  }
  workspaceOrigin = origin;
  if (workspaceNeedsLoad) {
    await workspace.webContents.loadURL(`${origin}/cockpit?surface=desktop`);
    workspaceNeedsLoad = false;
  }
  showSurface("workspace");
  return { opened: true };
}

async function getAccountAuth() {
  if (accountAuth) return accountAuth;
  await runtimeIdle;
  const config = await invoke("account-service");
  accountOrigin = endpoint(config.available ? config.officialOrigin : require("./package.json").ocOfficialHome);
  if (!testMode && new URL(accountOrigin).protocol !== "https:") throw new Error("官方账户入口必须使用 HTTPS。");
  accountAuth = createAccountAuth({
    officialOrigin: accountOrigin, session: session.fromPartition("persist:oc-workspace"),
    openBrowser: (url) => shell.openExternal(url),
  });
  return accountAuth;
}

async function openAccount() {
  const auth = await getAccountAuth();
  const state = await auth.getState();
  if (state.phase !== "signed_in") {
    showWindow();
    const result = state.phase === "waiting" ? state : await auth.begin();
    notify("oc:account-state", result);
    return result;
  }
  if (!accountView) accountView = remoteView("account");
  await accountView.webContents.loadURL(`${accountOrigin}/account?surface=desktop`);
  showSurface("account");
  return state;
}

async function openLink(raw) {
  if (typeof raw === "string" && raw.startsWith("contextoctopus:")) return handleAppLink(raw);
  return confirmExternal(raw);
}

async function handleAppLink(raw) {
  const action = appLink(raw);
  if (!window || window.isDestroyed()) { pendingAppLink = raw; return; }
  if (action === "account") return openAccount();
  if (action === "connection") { showWindow(); return { opened: true }; }
  resumeWindow();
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

function resumeWindow() {
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
}

function showWindow() {
  showSurface("connection");
  resumeWindow();
}

function background() {
  if (!tray) {
    const icon = nativeImage.createFromPath(iconPath);
    if (icon.isEmpty()) throw new Error("OC 应用图标缺失，请修复安装。");
    tray = new Tray(icon.resize({ width: 16, height: 16 }));
    tray.setToolTip("OC 主脑正在后台运行");
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: "打开 OC", click: resumeWindow },
      { label: "连接与运行状态", click: showWindow },
      { label: "退出 OC…", click: () => { showWindow(); window.close(); } },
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
  const central = lastState.mode === "create";
  if (!central) {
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
    detail: "停止这台电脑上的主脑后，已连接设备将暂时不可达。Agent 独立运行组件不随界面退出停止，项目不会删除。",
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

if (!app.requestSingleInstanceLock()) app.quit();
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
        { label: "连接与运行状态", click: showWindow },
        { label: "账户与设置", click: () => { void openAccount().catch((error) => dialog.showErrorBox("账户暂不可用", error.message)); } },
        { label: "退出…", accelerator: "CmdOrCtrl+Q", click: () => window.close() },
      ] },
      { label: "编辑", submenu: [{ role: "undo" }, { role: "redo" }, { type: "separator" }, { role: "cut" }, { role: "copy" }, { role: "paste" }, { role: "selectAll" }] },
      { label: "工作面", submenu: [
        { id: "workspace-back", label: "后退", accelerator: "Alt+Left", enabled: false, click: () => {
          try { navigateView(activeContents(), "back"); } catch (error) { dialog.showErrorBox("无法后退", error.message); }
        } },
        { id: "workspace-forward", label: "前进", accelerator: "Alt+Right", enabled: false, click: () => {
          try { navigateView(activeContents(), "forward"); } catch (error) { dialog.showErrorBox("无法前进", error.message); }
        } },
        { id: "workspace-reload", label: "刷新", accelerator: "CmdOrCtrl+R", enabled: false, click: () => {
          try { navigateView(activeContents(), "reload"); } catch (error) { dialog.showErrorBox("无法刷新", error.message); }
        } },
      ] },
    ]));
    window.webContents.on("will-navigate", (event) => event.preventDefault());
    window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    window.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
    window.webContents.session.setPermissionCheckHandler(() => false);
    window.on("resize", layout);
    window.on("close", (event) => { void closeWindow(event); });
    window.on("closed", () => {
      clearInterval(statusTimer);
      if (workspace && !workspace.webContents.isDestroyed()) workspace.webContents.close();
      if (accountView && !accountView.webContents.isDestroyed()) accountView.webContents.close();
      workspace = accountView = null;
    });
    ipcMain.handle("oc:invoke", async (event, value) => {
      authorize(event);
      const validated = request(value);
      const result = await invoke(validated.action, validated.input);
      if (validated.action === "disconnect-view" || (validated.action === "prepare-uninstall" && result.safeToUninstall)) {
        destroyView(workspace);
        workspace = null;
        workspaceOrigin = null;
        workspaceNeedsLoad = true;
        showSurface("connection");
      }
      return result;
    });
    ipcMain.handle("oc:workspace", async (event) => { authorize(event); return openWorkspace(); });
    ipcMain.handle("oc:menu", async (event) => {
      authorize(event);
      const menu = Menu.getApplicationMenu();
      if (!menu) throw new Error("应用菜单尚未就绪。");
      menu.popup({ window });
      return { opened: true };
    });
    ipcMain.handle("oc:history", async (event, action) => {
      authorize(event);
      const result = navigateView(activeContents(), action);
      notifyNavigation();
      return result;
    });
    ipcMain.handle("oc:surface", async (event, value) => {
      authorize(event);
      if (value !== "connection") throw new Error("不支持的页面操作。");
      showSurface("connection");
      return { surface };
    });
    ipcMain.handle("oc:account", async (event, action) => {
      authorize(event);
      if (!["status", "signin", "open", "cancel", "logout"].includes(action)) throw new Error("不支持的账户操作。");
      if (action === "open") return openAccount();
      const auth = await getAccountAuth();
      if (action === "status") return auth.getState();
      if (action === "signin") return auth.begin();
      if (action === "cancel") return auth.cancel();
      const result = await auth.logout();
      if (result.phase === "signed_out") { destroyView(accountView); accountView = null; showSurface("connection"); }
      return result;
    });
    ipcMain.handle("oc:external", async (event, value) => { authorize(event); return confirmExternal(value); });
    ipcMain.handle("oc:select-file", async (event, kind) => {
      authorize(event);
      if (!["releaseArchive", "configFile"].includes(kind)) throw new Error("不支持的文件类型。");
      const selected = await dialog.showOpenDialog(window, { properties: ["openFile"] });
      return selected.canceled ? null : selected.filePaths[0];
    });
    await window.loadFile(documentPath);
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
