import { defineConfig } from "vite";
import { resolve } from "node:path";

export default defineConfig(() => {
  const base = process.env.VITE_BASE_PATH || "/";
  if (base !== "./" && (!base.startsWith("/") || !base.endsWith("/"))) {
    throw new Error('VITE_BASE_PATH must be "./" or start and end with /');
  }

  return {
    base,
    build: {
      sourcemap: true,
      target: "es2022",
      rollupOptions: {
        input: {
          home: resolve(import.meta.dirname, "index.html"),
          privacy: resolve(import.meta.dirname, "privacy.html"),
        },
      },
    },
  };
});
