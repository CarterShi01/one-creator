export interface HomeMutationRejection {
  readonly status: 403 | 415;
  readonly error: "json_required" | "same_origin_required";
  readonly detail: string;
}

export function homeMutationRejection(
  headers: Readonly<Record<string, string | readonly string[] | undefined>>,
): HomeMutationRejection | null {
  const rawContentType = headers["content-type"];
  const contentType = String(Array.isArray(rawContentType) ? rawContentType[0] ?? "" : rawContentType ?? "")
    .split(";", 1)[0]?.trim().toLowerCase();
  if (contentType !== "application/json") {
    return {
      status: 415,
      error: "json_required",
      detail: "Home changes require application/json.",
    };
  }
  const rawSite = headers["sec-fetch-site"];
  const site = String(Array.isArray(rawSite) ? rawSite[0] ?? "" : rawSite ?? "").toLowerCase();
  if (site !== "same-origin") {
    return {
      status: 403,
      error: "same_origin_required",
      detail: "Home changes must come from this product origin.",
    };
  }
  return null;
}

