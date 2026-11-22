/** Pure request validation for on-demand body routes. */

export const MAX_ON_DEMAND_BODY_BYTES = 256 * 1024;
export const MAX_RESOURCE_WRITE_BYTES = 8 * 1024 * 1024;

const SLUG = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

export type PrincipalScope = { kind: string; id: string; projects?: string[] };

/** Validate an on-demand read inside one canonical Project Resource tree. */
export function projectResourceReadRequest(
  url: URL,
  project: string,
): { ref: string } | { error: string } {
  if (!SLUG.test(project)) return { error: "not_found" };
  const ref = (url.searchParams.get("ref") ?? "").trim();
  // Task context left the Project tree (`work://task/{id}/context`, ADR 0156); only
  // `project://<slug>/context/` refs are Project Resources.
  const contextPrefix = `project://${project}/context/`;
  if (!ref.startsWith(contextPrefix)) return { error: "not_found" };
  const tail = ref.slice(contextPrefix.length);
  if (!tail || ref.length > 4096 || /%(?:2f|5c)/i.test(tail)) {
    return { error: "not_found" };
  }
  let decoded: string;
  try { decoded = decodeURIComponent(tail); }
  catch { return { error: "not_found" }; }
  if (decoded.includes("%") || decoded.includes("\\") || decoded.includes("?")
      || decoded.includes("#") || decoded.includes("\0")) return { error: "not_found" };
  const parts = decoded.split("/");
  if (parts.some((part) => !part || part === "." || part === ".." || part.startsWith("."))) {
    return { error: "not_found" };
  }
  return { ref };
}

export function resourcePath(value: unknown, allowRoot = false): string | null {
  if (typeof value !== "string") return null;
  const path = value.trim();
  if (!path) return allowRoot ? "" : null;
  if (path.includes("\0") || path.includes("\\") || path.startsWith("/") || /^[A-Za-z]:/.test(path)) {
    return null;
  }
  const parts = path.split("/");
  if (parts.some((part) => !part || part === "." || part === "..")) return null;
  return path.length <= 1024 ? path : null;
}

const utf8 = new TextEncoder();
const byteLength = (text: string): number => utf8.encode(text).length;

export function boundedText(text: string, byteBudget: number) {
  const source = utf8.encode(text);
  // Same result as Node's Buffer#subarray().toString(): a cut multi-byte
  // sequence decodes to U+FFFD, which the loop below then trims away.
  let content = new TextDecoder().decode(source.subarray(0, byteBudget));
  while (byteLength(content) > byteBudget) content = content.slice(0, -1);
  return { content, bytes: byteLength(content),
           size: source.length, truncated: source.length > byteBudget };
}
