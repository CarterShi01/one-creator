"use strict";

const { app, BrowserWindow, Menu, Tray, nativeImage, ipcMain, dialog, shell } = require("electron");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { endpoint, externalUrl, request, trustedSender, productState } = require("./lib/policy.cjs");
const { invokeRuntime, runtimeCommand } = require("./lib/runtime.cjs");

const documentPath = path.join(__dirname, "ui", "index.html");
const iconPath = path.join(__dirname, "assets", "oc.png");
const documentUrl = pathToFileURL(documentPath).href;
const testMode = !app.isPackaged && process.env.OC_DESKTOP_TEST === "1";
const data = productState(process.argv, app.getPath("home"));
if (data.custom) app.setPath("userData", path.join(data.root, "browser-profile"));
if (testMode && process.env.OC_DESKTOP_TEST_STATE) app.setPath("userData", process.env.OC_DESKTOP_TEST_STATE);
let window;
let workspace;
let tray;
let busy = false;
let quitting = false;
let lastState = { mode: null, endpoint: null, phase: "unconfigured" };

function authorize(event) {
  if (!window || !trustedSender(event, window.webContents, documentUrl)) {
    throw new Error("只有 OC 本机接入界面可以执行此操作。");
  }
}

async function invoke(action, input = {}) {
  if (busy) throw new Error("另一项 OC 操作仍在进行，请等待它结束后再检查状态。");
  busy = true;
  try {
    const command = testMode && process.env.OC_DESKTOP_TEST_RUNTIME
      ? { file: process.execPath, args: [process.env.OC_DESKTOP_TEST_RUNTIME] }
      : runtimeCommand({
        packaged: app.isPackaged,
        resourcesPath: process.resourcesPath,
        python: app.isPackaged ? undefined : process.env.OC_DESKTOP_PYTHON || "python3",
      });
    // Electron's executable acts as Node only for the explicit development fixture.
    if (testMode) process.env.ELECTRON_RUN_AS_NODE = "1";
    let result;
    try {
      result = await invokeRuntime(command, {
        action, input,
        stateRoot: testMode
          ? path.join(app.getPath("userData"), "connection")
          : data.root,
      });
    } finally {
      if (testMode) delete process.env.ELECTRON_RUN_AS_NODE;
    }
    if (result.state) lastState = result.state;
    else if ("phase" in result) lastState = result;
    return result;
  } finally { busy = false; }
}

async function openWorkspace() {
  const state = await invoke("status");
  const current = state.state ?? state;
  if (!current.endpoint) throw new Error("请先建立或加入一个 OC。");
  const origin = endpoint(current.endpoint);
  let created = false;
  if (!workspace || workspace.isDestroyed()) {
    created = true;
    workspace = new BrowserWindow({
      width: 1440, height: 960, show: false, icon: iconPath, title: `OC — ${new URL(origin).host}`,
      webPreferences: {
        nodeIntegration: false, contextIsolation: true, sandbox: true,
        partition: "persist:oc-workspace",
        webSecurity: true, allowRunningInsecureContent: false,
      },
    });
    workspace.setMenuBarVisibility(false);
    workspace.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
    workspace.webContents.session.setPermissionCheckHandler(() => false);
    workspace.webContents.setWindowOpenHandler(({ url }) => {
      void confirmExternal(url).catch((error) => dialog.showErrorBox("无法打开链接", error.message));
      return { action: "deny" };
    });
    const guardNavigation = (event, url, _inPlace, isMainFrame = true) => {
      if (!isMainFrame) return;
      let target;
      try { target = externalUrl(url); }
      catch (error) {
        event.preventDefault();
        dialog.showErrorBox("链接已阻止", error.message);
        return;
      }
      // Existing identity redirects stay in the unprivileged browser context.
      workspace.setTitle(`OC — ${new URL(target).host}`);
    };
    workspace.webContents.on("will-navigate", guardNavigation);
    workspace.webContents.on("will-redirect", guardNavigation);
    workspace.webContents.on("will-attach-webview", (event) => event.preventDefault());
    workspace.webContents.on("did-navigate", (_event, url) => {
      workspace?.setTitle(`OC — ${new URL(url).host}`);
    });
    workspace.webContents.on("did-fail-load", (_event, code, _description, _url, isMainFrame) => {
      if (isMainFrame && code !== -3) dialog.showErrorBox("OC 页面暂不可达", "连接失败不会创建另一份本地 OC。请回到接入窗口检查地址和连接状态。");
    });
    workspace.on("close", (event) => { void closeWindow(event); });
  }
  if (created) await workspace.loadURL(`${origin}/cockpit`);
  window.hide();
  workspace.show();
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

function showWindow() {
  if (workspace && !workspace.isDestroyed()) workspace.hide();
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
}

function resumeWindow() {
  if (window.isVisible() || !workspace || workspace.isDestroyed()) {
    showWindow();
    return;
  }
  if (workspace.isMinimized()) workspace.restore();
  workspace.show();
  workspace.focus();
}

function background() {
  if (!tray) {
    const icon = nativeImage.createFromPath(iconPath);
    if (icon.isEmpty()) throw new Error("OC 应用图标缺失，请修复安装。");
    tray = new Tray(icon.resize({ width: 16, height: 16 }));
    tray.setToolTip("OC 正在后台运行");
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: "打开 OC", click: resumeWindow },
      { label: "接入与本机运行", click: showWindow },
      { label: "退出 OC…", click: () => { showWindow(); window.close(); } },
    ]));
    tray.on("click", resumeWindow);
  }
  window.hide();
  if (workspace && !workspace.isDestroyed()) workspace.hide();
}

async function closeWindow(event) {
  if (quitting || (testMode && process.env.OC_DESKTOP_TEST_CLOSE !== "1")) return;
  event.preventDefault();
  if (busy) {
    await dialog.showMessageBox(window, { message: "OC 操作仍在进行，请完成后再退出。" });
    return;
  }
  try {
    await invoke("status");
  } catch (error) {
    const { response } = await dialog.showMessageBox(window, {
      type: "warning", buttons: ["取消", "仅退出界面"], defaultId: 0, cancelId: 0,
      message: "无法确认本机运行状态",
      detail: `${error.message}\n仅退出界面不会停止或撤销可能仍在运行的本机服务。`,
    });
    if (response === 1) {
      quitting = true;
      tray?.destroy();
      app.quit();
    }
    return;
  }
  if (!lastState.mode) {
    quitting = true;
    tray?.destroy();
    app.quit();
    return;
  }
  const central = lastState.mode === "create";
  const { response } = await dialog.showMessageBox(window, {
    type: "question",
    buttons: ["取消", "继续后台运行", "停止本机运行并退出"],
    defaultId: 0, cancelId: 0,
    message: "关闭 OC",
    detail: central
      ? "这台电脑承载 OC 主脑。停止本机运行会使已连接的机器暂时无法访问。项目数据不会删除。"
      : "停止只影响本机受管执行，不会停止远端 OC，也不会删除项目。",
  });
  if (response === 1) {
    try { background(); }
    catch (error) { dialog.showErrorBox("无法转入后台", error.message); }
    return;
  }
  if (response !== 2) return;
  try {
    await invoke("disable-execution", { confirmed: true });
    if (central) await invoke("stop", { confirmed: true });
    quitting = true;
    tray?.destroy();
    app.quit();
  } catch (error) {
    dialog.showErrorBox("尚未安全停止", error.message);
  }
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => { if (window) resumeWindow(); });
  app.on("activate", () => { if (window) resumeWindow(); });
  app.on("before-quit", (event) => {
    if (!quitting && !testMode && window && !window.isDestroyed()) {
      event.preventDefault();
      showWindow();
      window.close();
    }
  });
  app.whenReady().then(() => {
    window = new BrowserWindow({
      width: 1100, height: 850, minWidth: 760, minHeight: 640,
      title: "OC", icon: iconPath, backgroundColor: "#101720",
      webPreferences: {
        preload: path.join(__dirname, "preload.cjs"),
        nodeIntegration: false, contextIsolation: true, sandbox: true,
        webSecurity: true,
      },
    });
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: "OC", submenu: [
        { label: "打开接入窗口", click: showWindow },
        { label: "退出…", accelerator: "CmdOrCtrl+Q", click: () => window.close() },
      ] },
      { label: "编辑", submenu: [{ role: "undo" }, { role: "redo" }, { type: "separator" }, { role: "cut" }, { role: "copy" }, { role: "paste" }, { role: "selectAll" }] },
    ]));
    window.webContents.on("will-navigate", (event) => event.preventDefault());
    window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    window.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
    window.webContents.session.setPermissionCheckHandler(() => false);
    window.on("close", (event) => { void closeWindow(event); });
    ipcMain.handle("oc:invoke", async (event, value) => {
      authorize(event);
      const validated = request(value);
      const result = await invoke(validated.action, validated.input);
      if ((validated.action === "disconnect" || (validated.action === "prepare-uninstall" && result.safeToUninstall))
          && workspace && !workspace.isDestroyed()) {
        workspace.destroy();
        showWindow();
      }
      return result;
    });
    ipcMain.handle("oc:workspace", async (event) => { authorize(event); return openWorkspace(); });
    ipcMain.handle("oc:external", async (event, value) => { authorize(event); return confirmExternal(value); });
    ipcMain.handle("oc:select-file", async (event, kind) => {
      authorize(event);
      if (!["releaseArchive", "configFile"].includes(kind)) throw new Error("不支持的文件类型。");
      const selected = await dialog.showOpenDialog(window, { properties: ["openFile"] });
      return selected.canceled ? null : selected.filePaths[0];
    });
    return window.loadFile(documentPath);
  }).catch((error) => {
    dialog.showErrorBox("OC 启动失败", error.message);
    quitting = true;
    app.quit();
  });
}
app.on("window-all-closed", () => { if (testMode || quitting) app.quit(); });
