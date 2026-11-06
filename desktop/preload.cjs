"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("oc", Object.freeze({
  invoke: (action, input = {}) => ipcRenderer.invoke("oc:invoke", { action, input }),
  openWorkspace: () => ipcRenderer.invoke("oc:workspace"),
  openExternal: (url) => ipcRenderer.invoke("oc:external", url),
  selectFile: (kind) => ipcRenderer.invoke("oc:select-file", kind),
}));
