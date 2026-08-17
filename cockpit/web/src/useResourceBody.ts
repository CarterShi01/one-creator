import { useCallback, useState } from "react";
import { ApiError, type MemoryBody } from "./api";

/**
 * The "open one indexed thing and read its body on demand" state machine.
 *
 * Every metadata-only surface in the cockpit needs the same four pieces of
 * state — which ref is selected, its body once fetched, whether a fetch is in
 * flight, and how the last one failed — and the same discipline: the snapshot
 * carries the index, the body arrives one item at a time.
 *
 * This was written three times independently (memory, notebook, and now
 * project intent) before being pulled out. The copies had already started to
 * diverge in how they surfaced errors, which is exactly the drift that makes
 * one surface silently swallow a failure the others report.
 *
 * The reader is injected rather than hardcoded, so the same machine drives any
 * `ref → body` endpoint without knowing which authority it is talking to.
 */
export function useResourceBody(reader: (ref: string) => Promise<MemoryBody>) {
  const [active, setActive] = useState<string | null>(null);
  const [body, setBody] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const open = useCallback(async (ref: string) => {
    setActive(ref);
    setBody(null);
    setError(null);
    setLoading(true);
    try {
      const result = await reader(ref);
      // truncation is disclosed rather than hidden: a body silently cut off is
      // a body the reader will draw wrong conclusions from
      setBody(result.content + (result.truncated ? "\n…(truncated)" : ""));
    } catch (reason) {
      setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason));
    } finally {
      setLoading(false);
    }
  }, [reader]);

  const reset = useCallback(() => {
    setActive(null);
    setBody(null);
    setError(null);
    setLoading(false);
  }, []);

  return { active, body, error, loading, open, reset };
}
