"use strict";

// The only bridge between the bundled OC interface and the native host.  Every
// call is validated again in the main process; the device credential never
// crosses this boundary.

const { contextBridge, ipcRenderer } = require("electron");

function listen(channel, callback) {
  const listener = (_event, value) => callback(value);
  ipcRenderer.on(channel, listener);
  return () => ipcRenderer.removeListener(channel, listener);
}

contextBridge.exposeInMainWorld("oc", Object.freeze({
  platform: process.platform,
  api: Object.freeze({
    request: (request) => ipcRenderer.invoke("oc:api", request),
  }),
  auth: Object.freeze({
    status: () => ipcRenderer.invoke("oc:auth", "status"),
    signIn: () => ipcRenderer.invoke("oc:auth", "signin"),
    cancel: () => ipcRenderer.invoke("oc:auth", "cancel"),
    signOut: () => ipcRenderer.invoke("oc:auth", "signout"),
    onChange: (callback) => listen("oc:auth-state", callback),
  }),
  server: Object.freeze({
    invoke: (action, input = {}) => ipcRenderer.invoke("oc:invoke", { action, input }),
    compatibility: () => ipcRenderer.invoke("oc:compatibility"),
    onState: (callback) => listen("oc:connection-state", callback),
  }),
  updates: Object.freeze({
    status: () => ipcRenderer.invoke("oc:update", { action: "status" }),
    check: () => ipcRenderer.invoke("oc:update", { action: "check" }),
    authorize: (code) => ipcRenderer.invoke("oc:update", { action: "authorize", code }),
    download: () => ipcRenderer.invoke("oc:update", { action: "download" }),
    install: () => ipcRenderer.invoke("oc:update", { action: "install" }),
    onChange: (callback) => listen("oc:update-state", callback),
  }),
  openAccount: () => ipcRenderer.invoke("oc:account"),
  openExternal: (url) => ipcRenderer.invoke("oc:external", url),
  openPath: (target) => ipcRenderer.invoke("oc:open-path", target),
  openMenu: () => ipcRenderer.invoke("oc:menu"),
}));
