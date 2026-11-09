"use strict";

const fs = require("node:fs");
const path = require("node:path");

if (process.versions.electron) {
  const { app, BrowserWindow } = require("electron");
  app.disableHardwareAcceleration();
  app.setPath("userData", process.argv[2]);
  app.whenReady().then(async () => {
    const window = new BrowserWindow({
      width: 1024, height: 1024, useContentSize: true, frame: false,
      show: false, transparent: true,
      webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: true },
    });
    await window.loadFile(path.resolve(__dirname, "..", "assets", "oc.svg"));
    await window.webContents.executeJavaScript("document.fonts.ready.then(() => true)");
    const png = await window.webContents.executeJavaScript(`new Promise((resolve, reject) => {
      const svg = new XMLSerializer().serializeToString(document.documentElement);
      const image = new Image();
      image.onerror = () => reject(new Error("Cannot rasterize OC vector"));
      image.onload = () => {
        const canvas = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
        canvas.width = 1024; canvas.height = 1024;
        const context = canvas.getContext("2d");
        if (!context) { reject(new Error("No 2D canvas")); return; }
        context.drawImage(image, 0, 0, 1024, 1024);
        resolve(canvas.toDataURL("image/png"));
      };
      image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    })`);
    const prefix = "data:image/png;base64,";
    if (typeof png !== "string" || !png.startsWith(prefix)) throw new Error("Invalid native icon render.");
    fs.writeFileSync(path.resolve(__dirname, "..", "assets", "oc.png"), Buffer.from(png.slice(prefix.length), "base64"));
    window.destroy();
    app.quit();
  }).catch((error) => { console.error(error.message); app.exit(1); });
} else {
  const { spawnSync } = require("node:child_process");
  const profile = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "oc-icon-render-"));
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  try {
    const result = spawnSync(require("electron"), [__filename, profile], {
      env, stdio: "inherit", timeout: 30000, windowsHide: true, shell: false,
    });
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error("OC icon generation failed.");
  } finally { fs.rmSync(profile, { recursive: true }); }
}
