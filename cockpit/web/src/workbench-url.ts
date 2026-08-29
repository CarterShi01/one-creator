/** Normalize the build-time browser-direct Runtime origin without secrets. */
export function normalizeWorkbenchUrl(
  raw: unknown,
  production = false,
  parentOrigin?: string,
): string | null {
  const candidate = String(raw ?? "").trim();
  if (!candidate) return null;
  try {
    const selected = new URL(candidate);
    if (!['http:', 'https:'].includes(selected.protocol)) return null;
    if (production && selected.protocol !== 'https:') return null;
    // Query/fragment can carry a bearer or login ticket and would then be
    // published forever in the static Vite bundle and browser history.
    if (selected.username || selected.password || selected.search || selected.hash) return null;
    // The pinned Web app owns a complete origin. A same-origin iframe would
    // make allow-scripts + allow-same-origin an ineffective sandbox, while a
    // subpath proxy would silently put runtime traffic back through Cockpit.
    if (selected.pathname !== '/') return null;
    if (parentOrigin && selected.origin === new URL(parentOrigin).origin) return null;
    return selected.toString();
  } catch {
    return null;
  }
}

/**
 * Resolve one opaque Provider Session id to Omnigent's public Web route.
 *
 * The id is inventory data, never a prompt, path, ticket, or credential.  A
 * deliberately small URL-safe alphabet keeps arbitrary Cockpit query input
 * from turning into a second origin, path traversal, or an upstream query.
 */
export function workbenchSessionUrl(base: string, rawSessionId: unknown): string {
  const sessionId = String(rawSessionId ?? "").trim();
  if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$/.test(sessionId)) return base;
  return new URL(`/c/${encodeURIComponent(sessionId)}`, base).toString();
}
