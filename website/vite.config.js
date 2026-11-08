import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { desktopDownloads } from "./scripts/desktop-downloads.mjs";
import { serverDownloads } from "./scripts/server-downloads.mjs";

function inlineWebsiteStyles() {
  let base;
  return {
    name: "contextoctopus-inline-website-styles",
    apply: "build",
    enforce: "post",
    configResolved(config) { base = config.base; },
    generateBundle(_options, bundle) {
      const styles = Object.entries(bundle).filter(
        ([fileName, output]) => output.type === "asset" && fileName.endsWith(".css"),
      );
      const pages = Object.values(bundle).filter(
        (output) => output.type === "asset" && output.fileName.endsWith(".html"),
      );

      if (!styles.length) throw new Error("website build produced no stylesheet to inline");

      for (const [fileName, stylesheet] of styles) {
        const escapedName = fileName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const stylesheetLink = new RegExp(`<link rel="stylesheet"[^>]*href="[^"]*${escapedName}"[^>]*>`);
        const css = base === "./"
          ? String(stylesheet.source).replaceAll("url(./", "url(./assets/")
          : String(stylesheet.source);
        if (css.includes("</style")) throw new Error("website stylesheet cannot be safely inlined");

        let references = 0;
        for (const page of pages) {
          const html = String(page.source);
          if (!stylesheetLink.test(html)) continue;
          page.source = html.replace(stylesheetLink, `<style data-bundled-styles>${css}</style>`);
          references += 1;
        }

        if (!references) throw new Error(`${fileName} is not referenced by a website document`);
        delete bundle[fileName];
      }
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, import.meta.dirname, ""), ...process.env };
  if (env.OC_DOWNLOADS_REQUIRED !== undefined && !["0", "1"].includes(env.OC_DOWNLOADS_REQUIRED)) {
    throw new Error("OC_DOWNLOADS_REQUIRED must be 0 or 1");
  }
  const base = env.VITE_BASE_PATH || "/";
  if (base !== "./" && (!base.startsWith("/") || !base.endsWith("/"))) {
    throw new Error('VITE_BASE_PATH must be "./" or start and end with /');
  }
  const socialImage = new URL(env.VITE_SOCIAL_IMAGE_URL || "https://contextoctopus.com/social-card.png");
  if (socialImage.protocol !== "https:" || socialImage.username || socialImage.password) {
    throw new Error("VITE_SOCIAL_IMAGE_URL must be a public HTTPS URL without credentials");
  }

  return {
    base,
    plugins: [
      {
        name: "oc-public-social-card",
        transformIndexHtml: {
          order: "pre",
          handler: (html) => html.replaceAll("%VITE_SOCIAL_IMAGE_URL%",
            socialImage.href.replaceAll("&", "&amp;").replaceAll('"', "&quot;")),
        },
      },
      desktopDownloads({
        artifactDirectory: env.OC_DOWNLOAD_ARTIFACT_DIR
          ? resolve(import.meta.dirname, env.OC_DOWNLOAD_ARTIFACT_DIR) : undefined,
        required: env.OC_DOWNLOADS_REQUIRED === "1",
      }),
      serverDownloads({
        directory: env.OC_SERVER_DOWNLOAD_DIR ? resolve(import.meta.dirname, env.OC_SERVER_DOWNLOAD_DIR) : undefined,
      }),
      react(),
      inlineWebsiteStyles(),
    ],
    resolve: {
      alias: {
        // Brand tokens and BrandMark only: the official site must not import the product kernel.
        "@oc-brand/design/styles": resolve(import.meta.dirname, "../frontend/workspace/src/design/styles"),
        "@oc-brand/ui/primitives": resolve(import.meta.dirname, "../frontend/workspace/src/ui/primitives"),
        "@oc/contract/home": resolve(import.meta.dirname, "../official/identity/contract/home.ts"),
      },
      // Aliased brand sources live outside this package; resolve React from here.
      dedupe: ["react", "react-dom"],
    },
    server: {
      fs: { allow: [resolve(import.meta.dirname, "..")] },
      proxy: {
        "/api": { target: env.OC_OFFICIAL_IDENTITY_ORIGIN || "http://127.0.0.1:18787", changeOrigin: false },
      },
    },
    build: {
      modulePreload: { polyfill: false },
      sourcemap: true,
      target: "es2022",
      rollupOptions: {
        input: {
          home: resolve(import.meta.dirname, "index.html"),
          start: resolve(import.meta.dirname, "start.html"),
          privacy: resolve(import.meta.dirname, "privacy.html"),
          account: resolve(import.meta.dirname, "account.html"),
        },
      },
    },
  };
});
