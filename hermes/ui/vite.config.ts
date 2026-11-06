import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
import { isAbsolute, relative, resolve } from "node:path";

const root = fileURLToPath(new URL(".", import.meta.url));

/** Fail closed even when a neighbouring OC source tree happens to exist. */
function independentSources() {
  return {
    name: "hermes-ui-independent-sources",
    enforce: "pre" as const,
    load(id: string) {
      const path = id.split("?")[0]!;
      if (!isAbsolute(path)) return null;
      const local = relative(root, resolve(path));
      if (local === ".." || local.startsWith("../") || isAbsolute(local)) {
        throw new Error(`Hermes UI source outside its own root denied: ${path}`);
      }
      return null;
    },
  };
}

export default defineConfig({
  root,
  plugins: [independentSources(), react()],
  build: {
    outDir: fileURLToPath(new URL("./dist", import.meta.url)),
    emptyOutDir: true,
    // Emit a root index for the private facade's same-origin static mount.
    sourcemap: false,
  },
});