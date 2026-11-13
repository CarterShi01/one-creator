import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

export function mobileStaticAssets(manifest) {
  const allowed = new Set(["index.html", "offline.html", "manifest.webmanifest", "favicon.svg", "app-icon-192.png", "app-icon-512.png"]);
  const mobile = Object.keys(manifest).filter((key) => key.startsWith("src/mobile-next/") && manifest[key].isDynamicEntry);
  if (!mobile.length || !manifest["index.html"]) throw new Error("PWA precache requires the real mobile and common entry graph");
  const queue = ["index.html", ...mobile], visited = new Set();
  while (queue.length) {
    const key = queue.pop();
    if (visited.has(key)) continue;
    visited.add(key);
    const chunk = manifest[key];
    if (!chunk || typeof chunk.file !== "string") throw new Error("Invalid static PWA dependency graph");
    allowed.add(chunk.file);
    for (const asset of [...chunk.css ?? [], ...chunk.assets ?? []]) allowed.add(asset);
    queue.push(...chunk.imports ?? []);
  }
  return allowed;
}

export async function mobilePrecache(entries, outDir) {
  const manifest = JSON.parse(await readFile(resolve(outDir, ".vite", "manifest.json"), "utf8"));
  const allowed = mobileStaticAssets(manifest);
  return { manifest: entries.filter((entry) => allowed.has(entry.url.replace(/^\//, "")) || /\.woff2?$/.test(entry.url)), warnings: [] };
}
