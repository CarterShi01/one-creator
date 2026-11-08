import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

export default defineConfig(({ command }) => ({
  base: command === "build" ? "/_oc_desktop/" : "/",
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
        if (modules.some((id) => /(?:^|[/\\])web-next(?:[/\\]|$)/.test(id))) {
          this.error("Desktop artifact must not depend on Web source or runtime");
        }
      },
    },
    react(),
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("../workspace/src", import.meta.url)),
      "@cockpit/workspace": fileURLToPath(new URL("../workspace/src/index.ts", import.meta.url)),
      "@oc/contract": fileURLToPath(new URL("../contract", import.meta.url)),
      "@cockpit/frontend-core": fileURLToPath(new URL("../frontend-core/src/index.ts", import.meta.url)),
    },
    dedupe: ["react", "react-dom", "@tanstack/react-query", "@patternfly/react-core", "@patternfly/react-icons", "zustand"],
  },
  build: { outDir: "dist", sourcemap: true, manifest: true },
}));
