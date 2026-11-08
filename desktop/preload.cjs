"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("oc", Object.freeze({
  platform: process.platform,
  openMenu: () => ipcRenderer.invoke("oc:menu"),
  invoke: (action, input = {}) => ipcRenderer.invoke("oc:invoke", { action, input }),
  openWorkspace: () => ipcRenderer.invoke("oc:workspace"),
  showConnection: () => ipcRenderer.invoke("oc:surface", "connection"),
  history: (action) => ipcRenderer.invoke("oc:history", action),
  onHistoryState: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on("oc:history-state", listener);
    return () => ipcRenderer.removeListener("oc:history-state", listener);
  },
  onSurfaceState: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on("oc:surface-state", listener);
    return () => ipcRenderer.removeListener("oc:surface-state", listener);
  },
  onConnectionState: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on("oc:connection-state", listener);
    return () => ipcRenderer.removeListener("oc:connection-state", listener);
  },
  account: (action) => ipcRenderer.invoke("oc:account", action),
  onAccountState: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on("oc:account-state", listener);
    return () => ipcRenderer.removeListener("oc:account-state", listener);
  },
  openExternal: (url) => ipcRenderer.invoke("oc:external", url),
  selectFile: (kind) => ipcRenderer.invoke("oc:select-file", kind),
}));
