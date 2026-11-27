import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, probeQueries, queryClient } from "@/query";
import { MobileAdmission } from "./MobileAdmission";
import { MobileMessagesSurface } from "./MobileMessagesSurface";
import { MobileWorkSurface } from "./MobileWorkSurface";
import { MobileLibrarySurface } from "./MobileLibrarySurface";
import { MobileUserSurface } from "./MobileUserSurface";
import { mobileHref, navigateMobile, navigateMobileHref, useMobileRoute, type MobileRoute } from "./mobile-router";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { BrandMark } from "@/ui/primitives/BrandMark";
import { useConnectionState } from "@/query/connection-state";
import { currentCacheIdentity } from "@/query/persistence";
import { peekRequestEpoch } from "@/platform/request-context";
import { getPlatformBridge } from "@/platform/runtime";
import { useMobileLocation } from "./mobile-router";
import "./mobile-next.css";

const tabIcons: Readonly<Record<MobileRoute, ReactNode>> = {
  messages: <path d="M4 6.5h16v9.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 16V6.5ZM4 12.5h4.5l1.2 2h4.6l1.2-2H20" />,
  work: <><path d="M10 7h10M10 12h10M10 17h10" /><path d="m4 7 1.2 1.2L7.2 6M4 12l1.2 1.2L7.2 11M4 17l1.2 1.2L7.2 16" /></>,
  library: <><path d="M4 5h6l2 2h8v13H4Z" /><path d="M8 11h8M8 15h6" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M5 21c0-5 3-7 7-7s7 2 7 7" /></>,
  desktop: <><rect x="3" y="4" width="18" height="13" rx="2" /><path d="M8 21h8M12 17v4" /></>,
};
const tabs: readonly (readonly [MobileRoute, string])[] = [["messages", "待处理"], ["work", "工作"], ["library", "资料"], ["user", "用户中心"]];

function DesktopHandoff() {
  const location = useMobileLocation(), params = new URL(location, window.location.origin).searchParams;
  const [notice, setNotice] = useState("");
  const original = params.get("from") || location;
  const safe = original.startsWith("/") && !original.startsWith("//") ? original : "/cockpit";
  return <section className="oc-mobile-next__surface" aria-label="桌面工作面交接">
    <h1>请在桌面客户端继续</h1><p>{params.get("surface") || "原审阅工作面"} 属于完整桌面工作台。私有 Web / 手机只保留待处理、工作进度结果、问题回答和停止、轻量资料、分享与账号必要入口。</p>
    <p>没有提交任何治理决定，也没有因隐藏页面而改变 HTTP / MCP / OAuth 授权。</p>
    <p>原地址已保留：<code>{safe}</code></p><button type="button" onClick={() => {
      void getPlatformBridge().copyText(safe).then(() => setNotice("已复制原工作面地址，可在连接同一私有实例的桌面客户端继续。"),
        () => setNotice("复制失败，请手动保留上方地址。"));
    }}>复制原工作面地址</button>{notice ? <p role="status">{notice}</p> : null}
    <button type="button" onClick={() => navigateMobile("messages")}>返回待处理</button>
  </section>;
}

function MobileNextShell({ onLogout }: { readonly onLogout: () => void }) {
  const route = useMobileRoute();
  // The phone's Agent tab (/m/chat) was retired; its old links land on /m.
  useEffect(() => { if (window.location.pathname === "/m/chat") navigateMobileHref("/m", true); }, []);
  useEffect(() => { document.title = `${tabs.find(([id]) => id === route)?.[1] ?? "桌面工作面"} · ${PRODUCT_NAME} 私有实例`; }, [route]);
  return <main className="oc-mobile-next">
    <header className="oc-mobile-next__topbar"><a href="/m" aria-label={`${PRODUCT_NAME} 移动工作台首页`}><BrandMark /><strong>{PRODUCT_NAME}</strong></a><button type="button" onClick={onLogout}>退出</button></header>
    <section className="oc-mobile-next__content" aria-live="polite">
      {route === "messages" ? <MobileMessagesSurface /> : null}
      {route === "work" ? <MobileWorkSurface /> : null}
      {route === "library" ? <MobileLibrarySurface /> : null}
      {route === "user" ? <MobileUserSurface /> : null}
      {route === "desktop" ? <DesktopHandoff /> : null}
    </section>
    <nav className="oc-mobile-next__nav" aria-label="主要导航">{tabs.map(([id, label]) => <a key={id} href={mobileHref(id)} aria-current={route === id ? "page" : undefined} onClick={(event) => { if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; event.preventDefault(); navigateMobile(id); }}><svg aria-hidden="true" viewBox="0 0 24 24">{tabIcons[id]}</svg><span>{label}</span></a>)}</nav>
  </main>;
}

export function MobileNextApplication() {
  const connection = useConnectionState();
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
    const resume = () => {
      void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
      refreshPrincipal();
    };
    window.addEventListener("cockpit-authentication-required", refreshPrincipal);
    window.addEventListener("cockpit-platform-resume", resume);
    return () => { window.removeEventListener("cockpit-authentication-required", refreshPrincipal); window.removeEventListener("cockpit-platform-resume", resume); };
  }, [refetch]);
  if (connection.compatibilityError) return <main className="oc-mobile-next__state" role="alert"><BrandMark /><h1>服务端版本暂不兼容</h1><p>{connection.compatibilityError}</p><button onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (connection.transitioning) return <main className="oc-mobile-next__state"><BrandMark /><h1>正在确认当前账号</h1><p>旧内容已隐藏。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (principal.isPending && connection.network === "offline") return <main className="oc-mobile-next__state" role="status"><BrandMark /><h1>当前离线</h1><p>这台设备还没有可恢复的会话和内容，连接后再试。不会排队提交写入。</p><button onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (principal.isPending) return <main className="oc-mobile-next__state" aria-busy="true"><BrandMark /><h1>正在打开 OC…</h1></main>;
  if ((principal.isError && principal.data === undefined)) return <main className="oc-mobile-next__state" role="alert"><BrandMark /><h1>{connection.network === "offline" ? "当前离线" : "暂时连不上 OC"}</h1><p>当前会话无法确认，其他账号的缓存不会显示。检查网络后重试。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (principal.data.login_required && !principal.data.authed) return <MobileAdmission />;
  const scope = `${currentCacheIdentity()?.server ?? window.location.origin}:${accessKey}:${peekRequestEpoch()}`;
  return <MobileNextShell key={scope} onLogout={() => admissionApi.logout()} />;
}
