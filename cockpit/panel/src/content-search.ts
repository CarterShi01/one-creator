/** Validation only; identity and corpus policy remain in the OC owner APIs. */
export function contentSearchRequest(url: URL, owner: "desk" | "memory"): URLSearchParams {
  const allowed = new Set(owner === "desk" ? ["query", "path", "limit"] : ["query", "limit"]);
  for (const key of url.searchParams.keys()) {
    if (!allowed.has(key) || url.searchParams.getAll(key).length !== 1) throw new Error("invalid_search_parameter");
  }
  const query = url.searchParams.get("query") ?? "";
  const limit = url.searchParams.get("limit") ?? "20";
  // eslint-disable-next-line no-control-regex -- Deliberately reject C0 controls at the request boundary.
  if (!query.trim() || query.length > 2000 || /[\x00-\x1f]/.test(query)) throw new Error("invalid_query");
  if (!/^[1-9][0-9]*$/.test(limit) || Number(limit) > 100) throw new Error("invalid_limit");
  const params = new URLSearchParams({ query: query.trim(), limit });
  if (owner === "desk") {
    const path = url.searchParams.get("path") ?? "";
    // eslint-disable-next-line no-control-regex -- Paths must reject C0 controls and DEL, not interpret them.
    if (path && (path.length > 4096 || /[\\%?#:{}\x00-\x1f\x7f]/.test(path)
      || path.split("/").some((part) => !part || part.startsWith(".") || part !== part.trim()))) throw new Error("invalid_path");
    params.set("path", path);
  }
  return params;
}