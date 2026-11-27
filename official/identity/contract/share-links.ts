const SHARE_ID = /^share_[A-Za-z0-9_-]{24}$/;

export function validShareId(value: unknown): value is string {
  return typeof value === "string" && SHARE_ID.test(value);
}

export function shareViewPath(id: string): string {
  if (!validShareId(id)) throw new TypeError("Invalid official share ID");
  return `/share/${id}`;
}

export function shareImportPath(id: string, instanceId?: string): string {
  if (!validShareId(id)) throw new TypeError("Invalid official share ID");
  if (instanceId !== undefined && !/^[A-Za-z0-9._~-]{1,128}$/.test(instanceId)) throw new TypeError("Invalid OC instance ID");
  return `/cockpit?${new URLSearchParams({
    v: "user", share: id, share_intent: "import", ...(instanceId ? { share_instance: instanceId } : {}),
  })}`;
}

export function shareImportAppHref(cockpitLocation: string, id: string, instanceId: string): string | null {
  if (!validShareId(id)) throw new TypeError("Invalid official share ID");
  if (!/^[A-Za-z0-9._~-]{1,128}$/.test(instanceId)) throw new TypeError("Invalid OC instance ID");
  const query = new URLSearchParams({ instance: instanceId, share: id });
  if (!/^https?:\/\//.test(cockpitLocation)) {
    return /^\/(?!\/)/.test(cockpitLocation) && !/[\\\x00-\x1f]/.test(cockpitLocation)
      ? `contextoctopus://import-share?${query}` : null;
  }
  let url: URL;
  try { url = new URL(cockpitLocation); } catch { return null; }
  if (!["https:", "http:"].includes(url.protocol) || url.username || url.password
      || (url.protocol === "http:" && !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))) return null;
  query.set("origin", url.origin);
  return `contextoctopus://import-share?${query}`;
}
