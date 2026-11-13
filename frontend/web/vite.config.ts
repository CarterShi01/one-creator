import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
import { VitePWA } from "vite-plugin-pwa";
import { mobilePrecache } from "./scripts/mobile-precache.mjs";

// The OC App serves the human API (/v1), MCP, health and the public setup contract.
const apiTarget = { target: process.env.OC_API_ORIGIN ?? "http://127.0.0.1:8932", changeOrigin: false };
const apiProxy = {
  "/v1": apiTarget,
  "/mcp": apiTarget,
  "/api/setup": apiTarget,
  "/health": apiTarget,
};

export default defineConfig({
  cacheDir: process.env.OC_VITE_CACHE_DIR,
  plugins: [
    {
      name: "cockpit-build-revision-html",
      enforce: "pre",
      transformIndexHtml: {
        order: "pre",
        handler: (html) => html.replaceAll(
          "%VITE_BUILD_REVISION%",
          process.env.VITE_BUILD_REVISION ?? "local",
        ),
      },
    },
    react(),
    VitePWA({
      strategies: "injectManifest", srcDir: "src/pwa", filename: "sw.js", injectRegister: false, manifest: false,
      injectManifest: {
        globPatterns: ["index.html", "offline.html", "manifest.webmanifest", "*.png", "*.svg", "assets/**/*.{js,css,woff,woff2}"],
        maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
        manifestTransforms: [(entries) => mobilePrecache(entries, fileURLToPath(new URL("./dist", import.meta.url)))],
      },
    }),
  ],
  resolve: {
    alias: [
      { find: "@", replacement: fileURLToPath(new URL("../workspace/src", import.meta.url)) },
      { find: "@frontend/workspace", replacement: fileURLToPath(new URL("../workspace/src/index.ts", import.meta.url)) },
      { find: "@oc/contract", replacement: fileURLToPath(new URL("../contract", import.meta.url)) },
      // Mirror tsconfig `paths`: the bare package is the index, subpaths are source modules.
      { find: /^@frontend\/frontend-core$/, replacement: fileURLToPath(new URL("../frontend-core/src/index.ts", import.meta.url)) },
      { find: /^@frontend\/frontend-core\/(.*)$/, replacement: `${fileURLToPath(new URL("../frontend-core/src", import.meta.url))}/$1` },
    ],
    dedupe: ["react", "react-dom", "@tanstack/react-query", "zustand"],
  },
  server: {
    fs: { allow: [".."] },
    proxy: apiProxy,
  },
  preview: { proxy: apiProxy },
  build: {
    outDir: "dist",
    // User runtimes are distributable product artifacts.  Keep application
    // sources out of the package until a protected symbol pipeline exists.
    sourcemap: false,
    manifest: true,
  },
});
