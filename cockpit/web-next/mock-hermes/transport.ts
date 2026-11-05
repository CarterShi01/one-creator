/** Same-origin private facade contract, not the product's authentication/client. */
export async function mockRequest(path: string, body?: Record<string, unknown>): Promise<Record<string, unknown>> {
  const response = await fetch(`/api/assistant/${path}`, { credentials: "same-origin",
    ...(body ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) } : {}) });
  if (!response.ok) throw new Error(`Private facade HTTP ${response.status}`);
  const value: unknown = await response.json();
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Invalid private facade response");
  return value as Record<string, unknown>;
}

export function rowsOf(value: Record<string, unknown>): Record<string, unknown>[] {
  const nested = value.sessions as Record<string, unknown> | undefined;
  const rows = Array.isArray(nested) ? nested : nested?.sessions ?? nested?.data ?? [];
  return Array.isArray(rows) ? rows.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object" && !Array.isArray(row)) : [];
}

export async function streamNativeEvents(id: string, signal: AbortSignal, receive: (frame: string) => void): Promise<void> {
  const response = await fetch(`/api/assistant/runs/${encodeURIComponent(id)}/events`, { credentials: "same-origin", signal, headers: { accept: "text/event-stream" } });
  if (!response.ok || !response.body) throw new Error(`Private native stream HTTP ${response.status}`);
  const reader = response.body.getReader(); const decoder = new TextDecoder(); let pending = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      if (pending.length > 262144) throw new Error("Native event frame exceeds local display limit");
      pending = pending.replace(/\r\n/g, "\n");
      let end: number;
      while ((end = pending.indexOf("\n\n")) >= 0) { receive(pending.slice(0, end)); pending = pending.slice(end + 2); }
      if (done) { if (pending.trim()) receive(pending); return; }
    }
  } finally { await reader.cancel(); reader.releaseLock(); }
}