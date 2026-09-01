export function persistenceKey(
  channel: string,
  principalScope: string,
  store: string,
  schemaVersion: number,
): string {
  const safe = (value: string) => encodeURIComponent(value || "anonymous");
  return `cockpit-next:${safe(channel)}:${safe(principalScope)}:${safe(store)}:v${schemaVersion}`;
}
