import { useQuery } from "@tanstack/react-query";
import { residentApi } from "@/query/resident.api";

export function MobileAgentSurface() {
  const query = useQuery({ queryKey: ["resident", "connections"], queryFn: ({ signal }) => residentApi.connections(signal), retry: false });
  return <section className="oc-mobile-next__surface" aria-label="Agent">
    <header className="oc-mobile-next__heading"><h1>Agent</h1><p>这里只查看外部 Agent 的上报，不接管会话，也不会自动执行。</p></header>
    {query.isPending ? <p role="status">正在读取 Agent 状态…</p> : query.isError && !query.data
      ? <p role="alert">暂时无法读取上报。<button type="button" onClick={() => void query.refetch()}>重新读取</button></p>
      : !query.data?.providers.length ? <p>尚未收到外部 Agent 上报，这不代表设备故障。</p>
        : <div className="oc-mobile-next__list">{query.data.providers.map((provider) => <article key={provider.ref}>
          <h2>{provider.display_name}</h2><p>{provider.state === "ready" ? "已就绪" : provider.state === "unavailable" ? "暂不可用" : "状态待确认"}</p>
          <p>观察时间：{provider.observed_at ? new Date(provider.observed_at).toLocaleString("zh-CN") : "未知"}</p>
          {provider.freshness.state !== "fresh" ? <p role="status">这份上报可能已过时，请以外部 Agent 当前状态为准。</p> : null}
          <ul>{query.data!.connections.filter((connection) => connection.provider_ref === provider.ref).map((connection) =>
            <li key={connection.ref}>{connection.name} · {connection.state === "connected" ? "已连接" : "仅有声明或等待确认"}</li>)}</ul>
        </article>)}</div>}
    {query.data?.partial ? <p className="oc-mobile-next__warning" role="status">部分上报暂时不可达。</p> : null}
  </section>;
}
