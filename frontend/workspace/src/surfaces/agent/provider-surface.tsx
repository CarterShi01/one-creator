import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { residentApi } from "@/query/resident.api";
import { IdentityBand } from "@/ui";

/** OC observations, not a proxy for a provider's private chat or native UI. */
export function ProviderSurface({ route, onNavigate }: {
  readonly route?: RouteSnapshot;
  readonly onNavigate?: (href: string) => void;
}) {
  const providers = useQuery({ queryKey: ["resident", "connections"],
    queryFn: ({ signal }) => residentApi.connections(signal), retry: false });
  const context = route?.params.provider_target;
  return <section className="oc-agent-directory" aria-label="外部 Agent 能力">
    <IdentityBand eyebrow="Workspace · External Agents" title="Agent 能力" />
    {context ? <p>当前上下文：<code>{context}</code>。在已授权 Agent 的普通 MCP 会话中引用此上下文。</p> : null}
    <p>Agent 独立运行，通过共同 MCP 身份访问 OC。此处只展示 Provider 上报事实，不接管原生会话。</p>
    {providers.isPending ? <p role="status">正在读取 Provider 上报…</p>
      : (providers.isError && providers.data === undefined) ? <p role="alert">Provider 上报暂不可达；这不是“没有接入”。<button type="button" onClick={() => void providers.refetch()}>重新读取</button></p>
      : !providers.data?.providers.length ? <section role="status"><h2>尚未连接外部 Agent</h2><p>产品可以独立使用。将你选择的 Agent 配置到 OC 的共同 MCP 入口后，在 Agent 中继续工作；不会自动安装执行引擎。</p></section>
      : <>{providers.data.partial ? <p role="status">部分上报尚未读取，缺失状态不代表离线。</p> : null}
        {providers.data.providers.map((provider) => <article key={provider.ref}>
          <h2>{provider.display_name}</h2><code>{provider.ref}</code>
          <p>{provider.state} · {provider.control_mode} · freshness: {provider.freshness.state}</p>
          <p>能力：{provider.offers.join(" · ") || "尚未上报"}</p>
          <small>观察时间：{provider.observed_at ?? "未知"}</small>
          {providers.data.connections.filter((connection) => connection.provider_ref === provider.ref).map((connection) => <p key={connection.ref}>{connection.name} · {connection.state} · {connection.freshness.state}</p>)}
        </article>)}</>}
    {onNavigate ? <button type="button" onClick={() => onNavigate("/cockpit?v=agent&agent_view=connections")}>查看 Agent 接入</button> : <a href="/cockpit?v=agent&agent_view=connections">查看 Agent 接入</a>}
  </section>;
}
