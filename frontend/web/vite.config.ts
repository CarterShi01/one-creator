import { defineConfig, type Plugin } from "vite";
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

const privateWebBundleEvidence: Plugin = {
  name: "oc-private-web-bundle-evidence",
  apply: "build",
  enforce: "post",
  generateBundle: { order: "post", handler(_options, bundle) {
    const outputs = Object.values(bundle).filter((entry) => entry.type === "chunk");
    if (!outputs.some((entry) => entry.isEntry && entry.facadeModuleId?.replaceAll("\\", "/").endsWith("/index.html"))) return;
    const moduleName = (id: string) => {
      const clean = id.replaceAll("\\", "/").replaceAll("\0", "");
      const frontend = clean.lastIndexOf("/frontend/");
      return frontend >= 0 ? clean.slice(frontend + 1) : clean.split("/").slice(-3).join("/");
    };
    const chunks = outputs.map((chunk) => ({
      file: chunk.fileName, bytes: Buffer.byteLength(chunk.code), entry: chunk.isEntry,
      imports: chunk.imports, dynamic_imports: chunk.dynamicImports,
      modules: Object.entries(chunk.modules).flatMap(([id, info]) => {
        if (typeof info.renderedLength !== "number") this.error("Private Web rendered-module evidence is unavailable");
        return info.renderedLength > 0 ? [{ id: moduleName(id), rendered_bytes: info.renderedLength }] : [];
      }),
    }));
    if (!chunks.length || chunks.some((chunk) => chunk.bytes > 0 && !chunk.modules.length)) this.error("Private Web build has no verifiable module ownership metadata");
    const modules = [...new Set(chunks.flatMap((chunk) => chunk.modules.map((module) => module.id)))].sort();
    const forbidden = modules.filter((id) => /^frontend\/workspace\/src\/(?:surfaces|floorplans)\//.test(id)
      || /node_modules\/(?:cytoscape(?:-dagre)?|dagre|@dagrejs)\//.test(id));
    if (forbidden.length) this.error(`Private Web contains desktop pages or heavy graph implementations: ${forbidden.join(", ")}`);
    this.emitFile({
      type: "asset", fileName: "private-web-bundle-evidence.json",
      source: JSON.stringify({
        schema: "oc.private-web-bundle/1", scope: "application JS, including dynamic chunks; service worker is built separately",
        total_js_bytes: chunks.reduce((sum, chunk) => sum + chunk.bytes, 0), rendered_module_count: modules.length,
        forbidden_desktop_or_graph_modules: forbidden, chunks,
      }, null, 2),
    });
  } },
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
    privateWebBundleEvidence,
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
      { find: "@oc/contract", replacement: fileURLToPath(new URL("../contract", import.meta.url)) },
      // Mirror tsconfig `paths`: the bare package is the index, subpaths are source modules.
      { find: /^@frontend\/frontend-core$/, replacement: fileURLToPath(new URL("../frontend-core/src/index.ts", import.meta.url)) },
      { find: /^@frontend\/frontend-core\/(.*)$/, replacement: `${fileURLToPath(new URL("../frontend-core/src", import.meta.url))}/$1` },
    ],
    dedupe: ["react", "react-dom", "@tanstack/react-query"],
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
