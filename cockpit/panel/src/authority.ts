/** Pure request validation for Memory and Desk on-demand routes. */

export const MAX_MEMORY_BYTES = 256 * 1024;
export const MAX_DESK_READ_BYTES = 1024 * 1024;
export const MAX_DESK_WRITE_BYTES = 8 * 1024 * 1024;
export const MAX_DESK_LIST = 1000;

const SLUG = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;
const GLOBAL_MEMORY = /^(MEMORY|USER|global-notes)\.md$/;

export type PrincipalScope = { kind: string; id: string; projects?: string[] };

export function memoryReadRequest(
  url: URL,
  _principal: PrincipalScope,
): { ref: string; byteBudget: number } | { error: string } {
  const ref = (url.searchParams.get("ref") ?? "").trim();
  const budget = Number(url.searchParams.get("byte_budget") ?? "65536");
  if (!Number.isInteger(budget) || budget < 1 || budget > MAX_MEMORY_BYTES) {
    return { error: "invalid_byte_budget" };
  }
  let match = /^memory:\/\/global\/([^/?#]+)$/.exec(ref);
  if (match) {
    if (!GLOBAL_MEMORY.test(match[1])) {
      return { error: "not_found" };
    }
    return { ref, byteBudget: budget };
  }
  match = /^memory:\/\/project\/([^/?#]+)$/.exec(ref);
  if (match && SLUG.test(match[1])) return { ref, byteBudget: budget };
  match = /^memory:\/\/project\/([^/?#]+)\/tasks\/([0-9]+)\/context(?:\/(.+))?$/.exec(ref);
  if (!match || !SLUG.test(match[1])) return { error: "not_found" };
  if (!/[1-9]/.test(match[2]) || ref.length > 4096) return { error: "not_found" };
  if (match[3]) {
    try {
      const parts = match[3].split("/").map((part) => decodeURIComponent(part));
      if (parts.some((part) => !part || part.startsWith(".") || part !== part.trim()
        || /[\\/%?#:{}\x00-\x1f\x7f]/.test(part))
        || !/\.(md|txt|yaml|yml|json)$/i.test(parts.at(-1) ?? "")) return { error: "not_found" };
    } catch { return { error: "not_found" }; }
  }
  return { ref, byteBudget: budget };
}

/**
 * A Project Intent node read request (ADR 0109).
 *
 * The ref pattern mirrors the private side's own `_REF_RE` in
 * `oc_app/modules/project_intent/domain/entities.py` — slug plus a `[ICADE]-` prefixed 12-hex node id.
 * Loosening it here would let a traversal-shaped ref reach the tool call.
 *
 * shared-team-v1 deliberately gives every active Account the same project
 * corpus. Authentication remains at the route boundary; this validator only
 * validates the ref and byte budget until project-scoped-v2 introduces one
 * central AccessDecision.
 */
export function projectIntentReadRequest(
  url: URL,
  _principal: PrincipalScope,
): { ref: string; byteBudget: number } | { error: string } {
  const ref = (url.searchParams.get("ref") ?? "").trim();
  const budget = Number(url.searchParams.get("byte_budget") ?? "65536");
  if (!Number.isInteger(budget) || budget < 1 || budget > MAX_MEMORY_BYTES) {
    return { error: "invalid_byte_budget" };
  }
  const match = /^project-intent:\/\/([^/?#]+)\/([ICADE]-[A-F0-9]{12})$/.exec(ref);
  if (!match || !SLUG.test(match[1])) return { error: "not_found" };
  return { ref, byteBudget: budget };
}

export function deskPath(value: unknown, allowRoot = false): string | null {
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

export function deskReadRequest(url: URL, operation: "list" | "stat" | "read"):
  { path: string; limit?: number; byte_budget?: number } | { error: string } {
  const path = deskPath(url.searchParams.get("path") ?? "", operation !== "read");
  if (path === null) return { error: "invalid_path" };
  if (operation === "list") {
    const limit = Number(url.searchParams.get("limit") ?? "200");
    return Number.isInteger(limit) && limit >= 1 && limit <= MAX_DESK_LIST
      ? { path, limit }
      : { error: "invalid_limit" };
  }
  if (operation === "read") {
    const byteBudget = Number(url.searchParams.get("byte_budget") ?? "262144");
    return Number.isInteger(byteBudget) && byteBudget >= 0 && byteBudget <= MAX_DESK_READ_BYTES
      ? { path, byte_budget: byteBudget }
      : { error: "invalid_byte_budget" };
  }
  return { path };
}

export function deskMutationRequest(operation: string, raw: unknown):
  { args: Record<string, unknown> } | { error: string } {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return { error: "invalid_body" };
  const body = raw as Record<string, unknown>;
  if (Object.hasOwn(body, "owner") || Object.hasOwn(body, "principal")) {
    return { error: "owner_is_authenticated" };
  }
  const allowed: Record<string, readonly string[]> = {
    write: ["path", "content", "encoding", "expected_etag"],
    mkdir: ["path"],
    move: ["source", "target", "expected_etag"],
    trash: ["path", "expected_etag"],
    restore: ["trash_id"],
  };
  if (!allowed[operation] || Object.keys(body).some((key) => !allowed[operation].includes(key))) {
    return { error: "unknown_field" };
  }
  if (operation === "restore") {
    return typeof body.trash_id === "string" && /^[0-9a-f]{32}$/.test(body.trash_id)
      ? { args: { trash_id: body.trash_id } }
      : { error: "invalid_trash_id" };
  }
  if (operation === "move") {
    const source = deskPath(body.source);
    const target = deskPath(body.target);
    if (!source || !target || typeof body.expected_etag !== "string" || !body.expected_etag) {
      return { error: "invalid_move" };
    }
    return { args: { source, target, expected_etag: body.expected_etag } };
  }
  const path = deskPath(body.path);
  if (!path) return { error: "invalid_path" };
  if (operation === "mkdir") return { args: { path } };
  if (operation === "trash") {
    return typeof body.expected_etag === "string" && body.expected_etag
      ? { args: { path, expected_etag: body.expected_etag } }
      : { error: "invalid_etag" };
  }
  if (typeof body.content !== "string") return { error: "invalid_content" };
  const encoding = body.encoding ?? "utf-8";
  if (encoding !== "utf-8" && encoding !== "base64") return { error: "invalid_encoding" };
  if (Buffer.byteLength(body.content, "utf8") > MAX_DESK_WRITE_BYTES) return { error: "body_too_large" };
  if (body.expected_etag !== undefined && typeof body.expected_etag !== "string") {
    return { error: "invalid_etag" };
  }
  return { args: { path, content: body.content, encoding,
                   ...(body.expected_etag ? { expected_etag: body.expected_etag } : {}) } };
}

export function boundedText(text: string, byteBudget: number) {
  const source = Buffer.from(text, "utf8");
  let content = source.subarray(0, byteBudget).toString("utf8");
  while (Buffer.byteLength(content, "utf8") > byteBudget) content = content.slice(0, -1);
  return { content, bytes: Buffer.byteLength(content, "utf8"),
           size: source.length, truncated: source.length > byteBudget };
}
