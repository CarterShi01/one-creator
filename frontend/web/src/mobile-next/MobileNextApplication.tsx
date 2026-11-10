import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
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

const tabIcons: Readonly<Record<MobileRoute, ReactNode>> = {
  messages: <path d="M4 6.5h16v9.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 16V6.5ZM4 12.5h4.5l1.2 2h4.6l1.2-2H20" />,
  chat: <><rect x="5" y="8" width="14" height="10" rx="2.5" /><path d="M12 8V5M9.5 12.5v1.5M14.5 12.5v1.5M3 12.5v2M21 12.5v2" /><circle cx="12" cy="4" r="1" /></>,
  work: <><path d="M10 7h10M10 12h10M10 17h10" /><path d="m4 7 1.2 1.2L7.2 6M4 12l1.2 1.2L7.2 11M4 17l1.2 1.2L7.2 16" /></>,
};
const tabs: readonly (readonly [MobileRoute, string])[] = [["messages", "消息"], ["chat", "Agent"], ["work", "工作"]];

function MobileNextShell({ principal, onLogout }: { readonly principal: PrincipalProbe; readonly onLogout: () => void }) {
  const route = useMobileRoute();
  const scope = `${principal.principal?.kind ?? "account"}:${principal.principal?.id ?? principal.user ?? "anonymous"}`;
  useEffect(() => { document.title = `${tabs.find(([id]) => id === route)?.[1] ?? "消息"} · ${PRODUCT_NAME}`; }, [route]);
  return <MobileContextProvider scope={scope}><main className="oc-mobile-next">
    <header className="oc-mobile-next__topbar"><a href="/m" aria-label={`${PRODUCT_NAME} 移动工作台首页`}><BrandMark /><strong>{PRODUCT_NAME}</strong></a><button type="button" onClick={onLogout}>退出</button></header>
    <section className="oc-mobile-next__content" aria-live="polite">
      {route === "messages" ? <MobileMessagesSurface /> : null}
      {route === "chat" ? <ProviderSurface /> : null}
      {route === "work" ? <MobileWorkSurface /> : null}
    </section>
    <nav className="oc-mobile-next__nav" aria-label="主要导航">{tabs.map(([id, label]) => <a key={id} href={mobileHref(id)} aria-current={route === id ? "page" : undefined} onClick={(event) => { if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; event.preventDefault(); navigateMobile(id); }}><svg aria-hidden="true" viewBox="0 0 24 24">{tabIcons[id]}</svg><span>{label}</span></a>)}</nav>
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
  if (principal.isPending) return <main className="oc-mobile-next__state" aria-busy="true"><BrandMark /><h1>正在打开 OC…</h1></main>;
  if (principal.isError) return <main className="oc-mobile-next__state" role="alert"><BrandMark /><h1>暂时连不上 OC</h1><p>检查网络后重试。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate />;
  return <MobileNextShell principal={principal.data} onLogout={() => admissionApi.logout()} />;
}
