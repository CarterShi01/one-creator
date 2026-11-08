/** Pure request validation for on-demand body routes. */

export const MAX_ON_DEMAND_BODY_BYTES = 256 * 1024;
export const MAX_RESOURCE_WRITE_BYTES = 8 * 1024 * 1024;

const SLUG = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

export type PrincipalScope = { kind: string; id: string; projects?: string[] };

/**
 * A Project Intent node read request (ADR 0109).
 *
 * The ref pattern mirrors the private side's own `_REF_RE` in
 * `oc_app/modules/project_intent/domain/entities.py` — slug plus a `[ICADE]-` prefixed 12-hex node id.
 * Loosening it here would let a traversal-shaped ref reach the tool call.
 *
 * The Panel validates only syntax and bounds. OC App resolves the caller's
 * live Project membership and deliberately maps inaccessible refs to not found.
 */
export function projectIntentReadRequest(
  url: URL,
  _principal: PrincipalScope,
): { ref: string; byteBudget: number } | { error: string } {
  const ref = (url.searchParams.get("ref") ?? "").trim();
  const budget = Number(url.searchParams.get("byte_budget") ?? "65536");
  if (!Number.isInteger(budget) || budget < 1 || budget > MAX_ON_DEMAND_BODY_BYTES) {
    return { error: "invalid_byte_budget" };
  }
  const match = /^project-intent:\/\/([^/?#]+)\/([ICADE]-[A-F0-9]{12})$/.exec(ref);
  if (!match || !SLUG.test(match[1]!)) return { error: "not_found" };
  return { ref, byteBudget: budget };
}

/** Validate an on-demand read inside one canonical Project Resource tree. */
export function projectResourceReadRequest(
  url: URL,
  project: string,
): { ref: string } | { error: string } {
  if (!SLUG.test(project)) return { error: "not_found" };
  const ref = (url.searchParams.get("ref") ?? "").trim();
  const contextPrefix = `project://${project}/context/`;
  const taskPrefix = `project://${project}/work/tasks/`;
  let tail = "";
  if (ref.startsWith(contextPrefix)) {
    tail = ref.slice(contextPrefix.length);
  } else if (ref.startsWith(taskPrefix)) {
    const task = /^(\d+)\/context\/(.+)$/.exec(ref.slice(taskPrefix.length));
    if (!task || /^0+$/.test(task[1]!)) return { error: "not_found" };
    tail = task[2]!;
  } else {
    return { error: "not_found" };
  }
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
