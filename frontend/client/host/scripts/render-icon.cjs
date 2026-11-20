"use strict";

const fs = require("node:fs");
const path = require("node:path");

const ICON_SIZES = Object.freeze([16, 24, 32, 48, 64, 128, 256]);
const DATA_URL_PREFIX = "data:image/png;base64,";

function decodePng(value) {
  if (typeof value !== "string" || !value.startsWith(DATA_URL_PREFIX)) {
    throw new Error("Invalid native icon render.");
  }
  return Buffer.from(value.slice(DATA_URL_PREFIX.length), "base64");
}

function buildIco(images) {
  if (!Array.isArray(images) || images.length !== ICON_SIZES.length) {
    throw new Error("Windows icon requires every owned size.");
  }
  const entries = images.map((image, index) => {
    const size = ICON_SIZES[index];
    if (image?.size !== size || !Buffer.isBuffer(image.png) || image.png.length === 0) {
      throw new Error("Windows icon images are incomplete.");
    }
    return image;
  });
  const directoryBytes = 6 + entries.length * 16;
  const header = Buffer.alloc(directoryBytes);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(entries.length, 4);
  let offset = directoryBytes;
  entries.forEach(({ size, png }, index) => {
    const entry = 6 + index * 16;
    header.writeUInt8(size === 256 ? 0 : size, entry);
    header.writeUInt8(size === 256 ? 0 : size, entry + 1);
    header.writeUInt8(0, entry + 2);
    header.writeUInt8(0, entry + 3);
    header.writeUInt16LE(1, entry + 4);
    header.writeUInt16LE(32, entry + 6);
    header.writeUInt32LE(png.length, entry + 8);
    header.writeUInt32LE(offset, entry + 12);
    offset += png.length;
  });
  return Buffer.concat([header, ...entries.map(({ png }) => png)]);
}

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
    const rendered = await window.webContents.executeJavaScript(`new Promise((resolve, reject) => {
      const svg = new XMLSerializer().serializeToString(document.documentElement);
      const image = new Image();
      image.onerror = () => reject(new Error("Cannot rasterize OC vector"));
      image.onload = () => {
        const draw = (size) => {
          const canvas = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
          canvas.width = size; canvas.height = size;
          const context = canvas.getContext("2d");
          if (!context) throw new Error("No 2D canvas");
          context.drawImage(image, 0, 0, size, size);
          return canvas.toDataURL("image/png");
        };
        try {
          resolve({ png: draw(1024), icons: ${JSON.stringify(ICON_SIZES)}.map((size) => ({ size, png: draw(size) })) });
        } catch (error) { reject(error); }
      };
      image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    })`);
    const png = decodePng(rendered?.png);
    const icons = (rendered?.icons ?? []).map((image) => ({ size: image.size, png: decodePng(image.png) }));
    fs.writeFileSync(path.resolve(__dirname, "..", "assets", "oc.png"), png);
    fs.writeFileSync(path.resolve(__dirname, "..", "assets", "oc.ico"), buildIco(icons));
    window.destroy();
    app.quit();
  }).catch((error) => { console.error(error.message); app.exit(1); });
} else if (require.main === module) {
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

module.exports = { ICON_SIZES, buildIco };
