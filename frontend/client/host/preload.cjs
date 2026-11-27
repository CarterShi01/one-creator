"use strict";

// The only bridge between the bundled OC interface and the native host.  Every
// call is validated again in the main process; the device credential never
// crosses this boundary.

const { contextBridge, ipcRenderer } = require("electron");

// A sandboxed Electron preload cannot load application-local CommonJS modules.
// Keep this tiny boundary formatter self-contained so one helper import can
// never prevent the entire native bridge from reaching the renderer.
function userFacingIpcError(value) {
  const raw = value instanceof Error ? value.message : String(value ?? "");
  const message = raw
    .replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, "")
    .trim();
  return new Error(message || "操作没有完成，请重试。");
}
let connectionEpoch = null;
ipcRenderer.on("oc:query-cache", (_event, value) => {
  if (Number.isSafeInteger(value?.epoch) && value.epoch >= 0) connectionEpoch = value.epoch;
});

async function invokeNative(channel, value, operationId = null, epoch = connectionEpoch) {
  let result;
  try { result = await ipcRenderer.invoke(channel, value, operationId, epoch); }
  catch (error) { throw userFacingIpcError(error); }
  if (Number.isSafeInteger(result?.connectionEpoch) && result.connectionEpoch >= 0) connectionEpoch = result.connectionEpoch;
  return result;
}

function listen(channel, callback) {
  const listener = (_event, value) => callback(value);
  ipcRenderer.on(channel, listener);
  return () => ipcRenderer.removeListener(channel, listener);
}

contextBridge.exposeInMainWorld("oc", Object.freeze({
  platform: process.platform,
  onNavigate: (callback) => listen("oc:navigate", callback),
  clipboard: Object.freeze({
    // Clipboard is intentionally connection-independent. A copy remains a
    // local action while the selected OC/account is changing.
    write: (text) => invokeNative("oc:clipboard", text, null, null),
  }),
  desktop: Object.freeze({
    state: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:desktop", { action: "state" }, operationId, epoch),
    configure: (input, operationId = null, epoch = connectionEpoch) => invokeNative("oc:desktop", { action: "configure", input }, operationId, epoch),
    notify: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:desktop", { action: "notify" }, operationId, epoch),
    observe: (callback) => listen("oc:desktop-state", callback),
  }),
  hosting: Object.freeze({
    state: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "state" }, operationId, epoch),
    enable: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "enable" }, operationId, epoch),
    disable: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "disable" }, operationId, epoch),
    remove: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "remove" }, operationId, epoch),
    addProject: (project, operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "add-project", input: project }, operationId, epoch),
    removeProject: (project, operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "remove-project", input: project }, operationId, epoch),
    configure: (settings, operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "configure", input: settings }, operationId, epoch),
    detectAgents: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "detect-agents" }, operationId, epoch),
    openLogin: (agentId, operationId = null, epoch = connectionEpoch) => invokeNative("oc:hosting", { action: "open-login", input: agentId }, operationId, epoch),
    observe: (callback) => listen("oc:hosting-state", callback),
  }),
  commands: Object.freeze({
    publish: (commands) => invokeNative("oc:commands", { action: "publish", commands }),
    observe: (callback) => listen("oc:command", callback),
    invokeHost: (id, operationId = null) => invokeNative("oc:commands", { action: "invoke", id }, operationId),
    observeQuit: (callback) => listen("oc:quit-request", callback),
    respondQuit: (requestId, response) => invokeNative("oc:commands", { action: "quit-response", requestId, response }),
  }),
  windows: Object.freeze({
    open: (href, operationId = null, epoch = connectionEpoch) => invokeNative("oc:window", href, operationId, epoch),
  }),
  /** Whether this window is in full screen; macOS reports changes, where its window buttons come and go. */
  windowState: Object.freeze({
    read: () => invokeNative("oc:window-state", undefined, null, null),
    observe: (callback) => listen("oc:window-state", callback),
    /** The palette's colours for the window behind the page and the window-button strip. */
    setColors: (colors) => invokeNative("oc:window-colors", colors, null, null),
  }),
  resourceChanges: Object.freeze({
    owner: "main",
    state: () => invokeNative("oc:resource-stream"),
    observe: (callback) => listen("oc:resource-stream", callback),
  }),
  queryPersistence: Object.freeze({
    restore: () => invokeNative("oc:query-cache", { action: "restore" }, null, null),
    persist: async (client, epoch) => (await invokeNative("oc:query-cache", { action: "persist", client, epoch }, null, null)).accepted,
    clear: () => invokeNative("oc:query-cache", { action: "clear" }, null, null),
    observe: (callback) => listen("oc:query-cache", callback),
  }),
  diagnostics: Object.freeze({
    capturesRequests: true,
    append: (entry) => ipcRenderer.invoke("oc:diagnostics", { action: "append", entry }),
    read: (operationId = null) => ipcRenderer.invoke("oc:diagnostics", { action: "read", operationId }),
    setEnabled: (enabled) => ipcRenderer.invoke("oc:diagnostics", { action: "enabled", enabled }),
    clear: () => ipcRenderer.invoke("oc:diagnostics", { action: "clear" }),
    export: () => ipcRenderer.invoke("oc:diagnostics", { action: "export" }),
    onOpen: (callback) => listen("oc:diagnostics-open", callback),
  }),
  api: Object.freeze({
    request: (request) => invokeNative("oc:api", request, request?.operationId ?? null, request?.connectionEpoch ?? connectionEpoch),
  }),
  auth: Object.freeze({
    status: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:auth", "status", operationId, epoch),
    signIn: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:auth", "signin", operationId, epoch),
    reopen: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:auth", "reopen", operationId, epoch),
    cancel: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:auth", "cancel", operationId, epoch),
    signOut: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:auth", "signout", operationId, epoch),
    onChange: (callback) => listen("oc:auth-state", callback),
  }),
  server: Object.freeze({
    invoke: (action, input = {}, operationId = null, epoch = connectionEpoch) => invokeNative("oc:invoke", { action, input }, operationId, epoch),
    compatibility: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:compatibility", undefined, operationId, epoch),
    onState: (callback) => listen("oc:connection-state", callback),
  }),
  updates: Object.freeze({
    status: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:update", { action: "status" }, operationId, epoch),
    check: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:update", { action: "check" }, operationId, epoch),
    download: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:update", { action: "download" }, operationId, epoch),
    install: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:update", { action: "install" }, operationId, epoch),
    onChange: (callback) => listen("oc:update-state", callback),
  }),
  openAccount: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:account", undefined, operationId, epoch),
  /** Opens the account page to choose which of the person's OC this computer connects to. */
  chooseAccountOc: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:account", "connect", operationId, epoch),
  takeChosenOc: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:chosen-oc", undefined, operationId, epoch),
  openOwnerClaim: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:owner-claim", undefined, operationId, epoch),
  openExternal: (url, operationId = null, epoch = connectionEpoch) => invokeNative("oc:external", url, operationId, epoch),
  openPath: (target, operationId = null, epoch = connectionEpoch) => invokeNative("oc:open-path", target, operationId, epoch),
  openMenu: (operationId = null, epoch = connectionEpoch) => invokeNative("oc:menu", undefined, operationId, epoch),
}));
