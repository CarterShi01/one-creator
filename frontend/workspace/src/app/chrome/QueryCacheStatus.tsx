import { updateConnectionState, useConnectionState } from "@/query/connection-state";
import { queryClient } from "@/query/client";
import { useSyncExternalStore } from "react";
import "./query-cache-status.css";

function subscribeToCache(listener: () => void): () => void {
  let active = true, queued = false;
  const unsubscribe = queryClient.getQueryCache().subscribe(() => {
    if (queued) return;
    queued = true;
    queueMicrotask(() => {
      queued = false;
      if (active) listener();
    });
  });
  return () => { active = false; unsubscribe(); };
}

function hasRetainedContent(): boolean {
  return queryClient.getQueryCache().getAll().some((query) => query.queryKey[0] !== "deployment-probe"
    && query.queryKey[0] !== "server-info" && query.isActive() && query.state.data !== undefined);
}

function currentPrincipalId(): string | null {
  const principal = queryClient.getQueryData<{ principal?: { id?: unknown } }>(["deployment-probe", "principal"]);
  return typeof principal?.principal?.id === "string" ? principal.principal.id : null;
}

/**
 * The two states that need nothing from the person (the stream is down and OC
 * checks on a timer; some data could not refresh) are a quiet word in the
 * header (SyncStatus). Everything the person must know about stays a banner.
 */
export function QueryCacheStatus({ onCheckConnection }: { readonly onCheckConnection?: (() => void) | undefined } = {}) {
  const state = useConnectionState();
  // TanStack registers a new Query while the component that called useQuery is
  // rendering. Its cache notification is synchronous, so forwarding it directly
  // would make React update this sibling during that render. Coalesce one
  // microtask instead; facts still reach the banner in the same browser turn.
  const retained = useSyncExternalStore(subscribeToCache, hasRetainedContent);
  const issues = [...new Set([state.cacheError, state.compatibilityError].filter((issue): issue is string => issue !== null))];
  const actionNotice = state.actionNotice?.principalId === currentPrincipalId() ? state.actionNotice : null;
  const message = state.network === "offline"
    ? retained ? "当前离线，正在显示上次读取的内容。操作不会排队提交。" : "当前离线，内容暂时无法读取。操作不会排队提交。"
    : issues.length ? null : !state.identityVerified ? "正在核对账号，上次读取的内容仅供查看。"
      : !state.compatible ? "正在确认服务端版本，内容仅供查看。" : null;
  if (!message && !issues.length && !state.actionError && !actionNotice) return null;
  return <aside className="oc-cache-status">
    {actionNotice ? <p role="status"><strong>{actionNotice.message}</strong>{actionNotice.detail ? ` ${actionNotice.detail}` : ""} <button type="button" onClick={() => updateConnectionState({ actionNotice: null })}>知道了</button></p> : null}
    {state.actionError ? <p role="alert">{state.actionError} <button type="button" onClick={() => updateConnectionState({ actionError: null })}>知道了</button></p> : null}
    {issues.map((issue) => <p role="alert" key={issue}>{issue}</p>)}
    {message ? <p role={actionNotice ? undefined : "status"}>{message}{state.network === "offline" && onCheckConnection
      ? <> <button type="button" onClick={onCheckConnection}>检查连接</button></> : null}</p> : null}
  </aside>;
}

/** A dot and a few words in the header: how fresh what you see is. */
export function SyncStatus() {
  const state = useConnectionState();
  const [tone, label, detail] = state.network === "offline" ? ["attention", "离线", "当前离线，正在显示上次读取的内容。"] as const
    : state.stale ? ["attention", "部分内容未刷新", "部分信息暂时无法刷新，正在显示上次读取的内容。"] as const
      : state.live === "degraded" ? ["idle", "定时同步中", "实时更新暂不可用，正在定时检查变化。"] as const
        : state.live === "connecting" ? ["idle", "正在连接", "正在连接实时更新。"] as const
          : ["positive", "已同步", "内容会随 Agent 的改动实时更新。"] as const;
  // Not a live region: the banner announces what needs the person; this is a glance.
  return <span className="oc-sync-status" data-tone={tone} data-live={state.live} title={detail}>
    <i aria-hidden="true" />{label}<span className="oc-visually-hidden">：{detail}</span>
  </span>;
}
