import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  root: fileURLToPath(new URL("./mock-hermes", import.meta.url)),
  plugins: [react()],
  build: {
    outDir: fileURLToPath(new URL("./dist-mock-hermes", import.meta.url)),
    emptyOutDir: true,
    // The facade serves /ui/index.html; do not emit mock-hermes/index.html.
    sourcemap: false,
  },
});