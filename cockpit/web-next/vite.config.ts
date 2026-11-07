import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

const apiProxy = {
  "/api": {
    target: process.env.OC_API_ORIGIN ?? "http://127.0.0.1:8787",
    changeOrigin: false,
  },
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
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
      "@oc/contract": fileURLToPath(new URL("../contract", import.meta.url)),
      "@cockpit/frontend-core": fileURLToPath(new URL("../frontend-core/src/index.ts", import.meta.url)),
    },
  },
  server: {
    proxy: apiProxy,
  },
  preview: { proxy: apiProxy },
  build: {
    outDir: "dist",
    sourcemap: true,
    manifest: true,
  },
});
