import type { Manifest } from "vite";

export function mobileStaticAssets(manifest: Manifest): Set<string>;
export function mobilePrecache<T extends { readonly url: string }>(
  entries: T[], outDir: string,
): Promise<{ manifest: T[]; warnings: string[] }>;
