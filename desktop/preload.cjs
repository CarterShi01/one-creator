"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("oc", Object.freeze({
  invoke: (action, input = {}) => ipcRenderer.invoke("oc:invoke", { action, input }),
  openWorkspace: () => ipcRenderer.invoke("oc:workspace"),
  account: (action) => ipcRenderer.invoke("oc:account", action),
  onAccountState: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on("oc:account-state", listener);
    return () => ipcRenderer.removeListener("oc:account-state", listener);
  },
  openExternal: (url) => ipcRenderer.invoke("oc:external", url),
  selectFile: (kind) => ipcRenderer.invoke("oc:select-file", kind),
}));
