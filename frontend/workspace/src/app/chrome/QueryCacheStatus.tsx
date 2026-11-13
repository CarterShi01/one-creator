import { updateConnectionState, useConnectionState } from "@/query/connection-state";
import { queryClient } from "@/query/client";
import { useSyncExternalStore } from "react";
import "./query-cache-status.css";

export function QueryCacheStatus() {
  const state = useConnectionState();
  const retained = useSyncExternalStore((listener) => queryClient.getQueryCache().subscribe(listener),
    () => queryClient.getQueryCache().getAll().some((query) => query.queryKey[0] !== "deployment-probe"
      && query.queryKey[0] !== "server-info" && query.isActive() && query.state.data !== undefined));
  const issues = [...new Set([state.cacheError, state.compatibilityError].filter((issue): issue is string => issue !== null))];
  const message = state.network === "offline"
    ? retained ? "当前离线，正在显示上次读取的内容。操作不会排队提交。" : "当前离线，内容暂时无法读取。操作不会排队提交。"
    : issues.length ? null : !state.identityVerified ? "正在核对账号，上次读取的内容仅供查看。"
      : !state.compatible ? "正在确认服务端版本，内容仅供查看。"
        : state.stale ? "部分信息暂时无法刷新，正在显示上次读取的内容。"
          : state.live === "degraded" ? "实时更新暂不可用，正在定时检查变化。" : null;
  if (!message && !issues.length && !state.actionError) return null;
  return <aside className="oc-cache-status">
    {state.actionError ? <p role="alert">{state.actionError} <button type="button" onClick={() => updateConnectionState({ actionError: null })}>知道了</button></p> : null}
    {issues.map((issue) => <p role="alert" key={issue}>{issue}</p>)}
    {message ? <p role="status">{message}</p> : null}
  </aside>;
}
