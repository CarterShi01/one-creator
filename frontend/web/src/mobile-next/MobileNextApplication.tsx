import { useEffect, useLayoutEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, probeQueries, queryClient, type PrincipalProbe } from "@/query";
import { AdmissionGate } from "@frontend/workspace";
import { MobileContextProvider } from "./mobile-context";
import { MobileMessagesSurface } from "./MobileMessagesSurface";
import { ProviderSurface } from "@/surfaces/agent/provider-surface";
import { MobileWorkSurface } from "./MobileWorkSurface";
import { mobileHref, navigateMobile, useMobileRoute, type MobileRoute } from "./mobile-router";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { BrandMark } from "@/ui/primitives";

function MobileNextShell({ principal, onLogout }: { readonly principal: PrincipalProbe; readonly onLogout: () => void }) {
  const route = useMobileRoute();
  const scope = `${principal.principal?.kind ?? "account"}:${principal.principal?.id ?? principal.user ?? "anonymous"}`;
  useEffect(() => { document.title = `${route === "messages" ? "消息" : route === "chat" ? "外部 Agent" : "进行中"} · ${PRODUCT_NAME}`; }, [route]);
  const tabs: readonly [MobileRoute, string, string][] = [["messages", "消息", "收件"], ["chat", "Agent", "能力"], ["work", "进行中", "Root"]];
  return <MobileContextProvider scope={scope}><main className="oc-mobile-next">
    <header className="oc-mobile-next__topbar"><a href="/m" aria-label={`${PRODUCT_NAME} 移动工作台首页`}><BrandMark /></a><div><strong>{PRODUCT_NAME.toUpperCase()}</strong><small>随身指令台</small></div><button type="button" onClick={onLogout}>退出</button></header>
    <section className="oc-mobile-next__content" aria-live="polite">
      {route === "messages" ? <MobileMessagesSurface onChat={() => navigateMobile("chat")} /> : null}
      {route === "chat" ? <ProviderSurface /> : null}
      {route === "work" ? <MobileWorkSurface onChat={() => navigateMobile("chat")} /> : null}
    </section>
    <nav className="oc-mobile-next__nav" aria-label="Mobile Next 导航">{tabs.map(([id, label, signal]) => <a key={id} href={mobileHref(id)} aria-current={route === id ? "page" : undefined} onClick={(event) => { if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; event.preventDefault(); navigateMobile(id); }}><small>{signal}</small><strong>{label}</strong></a>)}</nav>
  </main></MobileContextProvider>;
}

export function MobileNextApplication() {
  const principal = useQuery(probeQueries.principal());
  const refetch = principal.refetch;
  const priorAccess = useRef<string | null>(null);
  const accessKey = principal.data?.principal
    ? `${principal.data.principal.id}:${principal.data.principal.permission_revision ?? 0}:${principal.data.principal.access_revision ?? 0}`
    : "anonymous";
  useEffect(() => {
    if (principal.isPending) return;
    if (priorAccess.current !== null && priorAccess.current !== accessKey) {
      void queryClient.resetQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
    }
    priorAccess.current = accessKey;
  }, [accessKey, principal.isPending]);
  useLayoutEffect(() => {
    const refreshPrincipal = () => { void refetch({ cancelRefetch: false }); };
    window.addEventListener("cockpit-authentication-required", refreshPrincipal);
    return () => window.removeEventListener("cockpit-authentication-required", refreshPrincipal);
  }, [refetch]);
  if (principal.isPending) return <main className="oc-mobile-next__state" aria-busy="true"><span>IDENTITY</span><h1>正在恢复指令台</h1></main>;
  if (principal.isError) return <main className="oc-mobile-next__state" role="alert"><span>CONNECTION</span><h1>无法确认当前会话</h1><button type="button" onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate />;
  return <MobileNextShell principal={principal.data} onLogout={() => admissionApi.logout()} />;
}
