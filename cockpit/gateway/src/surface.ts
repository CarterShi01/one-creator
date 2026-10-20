import { PUBLIC_SURFACE, type PublicPath } from "./public-surface.generated.js";

/**
 * The upstream decision for one raw request path, shared by the server and
 * the smoke so the rule exists exactly once.
 *
 * Which paths are public is not decided here: `PUBLIC_SURFACE` is generated
 * from the OC App's own declaration, so a Client call cannot ship without the
 * gateway forwarding it. This module only applies the shape rules that keep
 * the gateway from becoming an SSRF pivot: a path, never a URL, and no
 * traversal.
 */
export function publicPathOf(
  rawPath: string,
  surface: readonly PublicPath[] = PUBLIC_SURFACE,
): PublicPath | null {
  if (!rawPath.startsWith("/")) return null;
  if (rawPath.includes("..")) return null;
  const bare = rawPath.split("?", 1)[0]!;
  return surface.find((entry) => (
    entry.match === "prefix" ? bare.startsWith(entry.path) : bare === entry.path
  )) ?? null;
}
