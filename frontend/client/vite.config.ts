import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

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
    dedupe: ["react", "react-dom", "@tanstack/react-query", "@patternfly/react-core", "@patternfly/react-icons", "zustand"],
  },
  // Fonts and styles resolve from the shared Workspace package next door.
  server: { fs: { allow: [".."] } },
  build: { outDir: "dist", sourcemap: false, manifest: true },
}));
