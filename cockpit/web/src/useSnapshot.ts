import { useCallback, useEffect, useState } from "react";
import { ApiError, OFFLINE, fetchCockpit } from "./api";
import { fixture } from "./fixture";
import type { CockpitSnapshot } from "./types";

/**
 * Snapshot fetching, where the loading/ok/error states land (staleness is
 * judged separately by the freshness badge).
 *
 * Offline mode uses the fixture instead. Not laziness — this is an
 * explicitly required capability: the frontend must be fully developable
 * offline, never held hostage to the bus or the private side's availability.
 */

/** The bus pushes every ten minutes; polling the panel every two minutes
 is enough, without adding needless load to a public-facing service. */
const POLL_MS = 120_000;

export type SnapshotState =
  | { status: "loading"; snapshot: null; error: null }
  | { status: "ok"; snapshot: CockpitSnapshot; error: null }
  | { status: "error"; snapshot: CockpitSnapshot | null; error: string };

export function useSnapshot() {
  const [state, setState] = useState<SnapshotState>({ status: "loading", snapshot: null, error: null });

  const load = useCallback(async (refresh = false) => {
    if (OFFLINE) {
      setState({ status: "ok", snapshot: fixture, error: null });
      return;
    }
    try {
      const snapshot = await fetchCockpit(refresh);
      setState({ status: "ok", snapshot, error: null });
    } catch (e) {
      setState((prev) => ({ status: "error", snapshot: prev.snapshot, error: describe(e) }));
    }
  }, []);

  useEffect(() => {
    void load();
    if (OFFLINE) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  return { ...state, reload: () => void load(true), offline: OFFLINE };
}

/** Compresses an exception into one human-readable reason — an error is
 itself context a person has to absorb, and must never render as a raw
 object dump. */
function describe(e: unknown): string {
  if (!(e instanceof ApiError)) return e instanceof Error ? e.message : String(e);
  if (e.status === 401) return "准入被拒:缺少或无效的 token";
  // 0 means the fetch itself never succeeded; 502/503/504 mean the reverse
  // proxy is alive but the panel service behind it isn't up
  if (e.status === 0 || (e.status >= 502 && e.status <= 504)) {
    return `面板服务不可达(${e.status || "网络中断"})—— 确认 api 服务是否在跑`;
  }

  const detail =
    e.detail == null
      ? ""
      : typeof e.detail === "string"
        ? e.detail
        : JSON.stringify(e.detail);

  // an empty object carries no information — never show a person a raw
  // "{}"
  return detail && detail !== "{}" ? `${e.message} — ${detail.slice(0, 160)}` : e.message;
}
