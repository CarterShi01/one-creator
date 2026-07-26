import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchCockpit } from "./api";
import { fixture } from "./fixture";
import type { CockpitSnapshot } from "./types";

/**
 * 快照拉取 —— §6 的四态在这里落地:loading / ok / error / (stale 由 FreshnessBadge 判)。
 *
 * **离线模式**:`VITE_OC_OFFLINE=1` 时用 fixture。这不是懒,是 PLAN M2 明确要的能力
 * ——"前端可完全离线开发",不被 bus 或私域的可用性绑架。
 */

const OFFLINE = import.meta.env.VITE_OC_OFFLINE === "1";

/** bus 是 10 分钟一推,面板每 2 分钟轮一次足够,且不给公网服务添无谓负载。 */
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

/** 把异常压成一行**人能读懂**的因由 —— 报错本身也是要被人吸收的上下文,不能吐 [object Object]。 */
function describe(e: unknown): string {
  if (!(e instanceof ApiError)) return e instanceof Error ? e.message : String(e);
  if (e.status === 401) return "准入被拒:缺少或无效的 token";
  // 0 = fetch 都没成功;502/503/504 = 反代活着但后面的面板服务没起来
  if (e.status === 0 || (e.status >= 502 && e.status <= 504)) {
    return `面板服务不可达(${e.status || "网络中断"})—— 确认 opc/api 是否在跑`;
  }

  const detail =
    e.detail == null
      ? ""
      : typeof e.detail === "string"
        ? e.detail
        : JSON.stringify(e.detail);

  // 空对象等于没信息,别把 "{}" 摆到人脸上
  return detail && detail !== "{}" ? `${e.message} — ${detail.slice(0, 160)}` : e.message;
}
