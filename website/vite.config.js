import { defineConfig } from "vite";
import { resolve } from "node:path";

function inlineWebsiteStyles(base) {
  return {
    name: "contextoctopus-inline-website-styles",
    apply: "build",
    enforce: "post",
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

export default defineConfig(() => {
  const base = process.env.VITE_BASE_PATH || "/";
  if (base !== "./" && (!base.startsWith("/") || !base.endsWith("/"))) {
    throw new Error('VITE_BASE_PATH must be "./" or start and end with /');
  }

  return {
    base,
    plugins: [inlineWebsiteStyles(base)],
    build: {
      modulePreload: { polyfill: false },
      sourcemap: true,
      target: "es2022",
      rollupOptions: {
        input: {
          home: resolve(import.meta.dirname, "index.html"),
          start: resolve(import.meta.dirname, "start.html"),
          privacy: resolve(import.meta.dirname, "privacy.html"),
        },
      },
    },
  };
});
