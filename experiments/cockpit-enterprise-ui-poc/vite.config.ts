import { resolve } from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      input: {
        index: resolve(__dirname, "index.html"),
        patternfly: resolve(__dirname, "patternfly.html"),
        ui5: resolve(__dirname, "ui5.html"),
      },
    },
  },
});
