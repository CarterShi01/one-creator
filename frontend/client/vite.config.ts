import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

const apiOrigin = process.env.OC_API_ORIGIN?.trim();
const apiProxy = apiOrigin ? Object.fromEntries(["/v1", "/mcp", "/api/setup", "/health"].map((path) => [
  path, { target: apiOrigin, changeOrigin: false },
])) : undefined;

export default defineConfig(() => ({
  // The client serves this build from its own oc-app://workspace/ protocol.
  base: "/",
  cacheDir: process.env.OC_VITE_CACHE_DIR,
  plugins: [
    {
      name: "cockpit-desktop-build-contract",
      enforce: "pre",
      transformIndexHtml: {
        order: "pre",
        handler: (html) => html.replaceAll("%VITE_BUILD_REVISION%", process.env.VITE_BUILD_REVISION ?? "local"),
      },
      generateBundle() {
        const modules = [...this.getModuleIds()];
        if (modules.some((id) => /(?:^|[/\\])frontend[/\\]web(?:[/\\]|$)/.test(id))) {
          this.error("Desktop artifact must not depend on Web source or runtime");
        }
      },
    },
    react(),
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
  // Fonts and styles resolve from the shared Workspace package next door.
  // The host's build outputs live under this directory (a packaged application and
  // its runtime are thousands of files); watching them slows every page the
  // development server serves, enough to fail the long-task checks.
  server: {
    fs: { allow: [".."] },
    watch: { ignored: ["**/host/dist/**", "**/host/build/**", "**/host/app/**"] },
    ...(apiProxy ? { proxy: apiProxy } : {}),
  },
  preview: apiProxy ? { proxy: apiProxy } : {},
  build: { outDir: "dist", sourcemap: false, manifest: true },
}));
