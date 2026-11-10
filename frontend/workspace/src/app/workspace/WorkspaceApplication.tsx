import { BrandMark } from "@/ui/primitives";
import { useEffect, useLayoutEffect, useMemo, useRef, type ComponentType } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, probeQueries, queryClient, type PrincipalProbe } from "@/query";
import { PreferencesProvider, WorkspaceUiProvider } from "@/state";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { getPlatformBridge } from "@/platform/runtime";
import { useWorkspaceController } from "./useWorkspaceController";

export interface WorkspaceShellProps {
  readonly principal: PrincipalProbe;
  readonly onLogout: () => void;
  readonly controller: ReturnType<typeof useWorkspaceController>;
}

function ApplicationShell({ shell: Shell, principal, onLogout }: {
  readonly shell: ComponentType<WorkspaceShellProps>;
  readonly principal: PrincipalProbe;
  readonly onLogout: () => void;
}) {
  const controller = useWorkspaceController();
  return <Shell principal={principal} onLogout={onLogout} controller={controller} />;
}

export function AdmissionGate() {
  const entry = useMemo(() => {
    const current = new URL(window.location.href);
    const error = current.searchParams.get("auth_error");
    current.searchParams.delete("auth_error");
    const returnTo = `${current.pathname}${current.search}${current.hash}`;
    return { error, returnTo, loginUrl: admissionApi.loginUrl(returnTo) };
  }, []);
  useEffect(() => {
    if (!entry.error) admissionApi.signIn(entry.returnTo);
  }, [entry]);
  const message = entry.error === "identity_not_linked"
    ? "身份已经验证，但此邮箱尚未获准进入这个 ContextOctopus 实例。请联系实例 Owner。"
    : entry.error === "cancelled"
      ? "你已取消登录；没有任何内容发生变化。"
      : entry.error === "sign_in_expired"
        ? "本次登录请求已经过期，请重新开始。"
        : entry.error ? "登录没有完成，请重新尝试。" : "正在前往安全登录页…";
  return <main className="oc-admission-gate"><section>
    <div className="oc-admission-gate__brand"><BrandMark /><span>{PRODUCT_NAME}</span></div>
    <header><strong>{entry.error ? "登录没有完成" : "正在登录"}</strong><p>{message}</p></header>
    {entry.error ? <p className="oc-admission-gate__error oc-visually-hidden" role="alert">{message}</p> : <p role="status">你可以使用 Google 账号或邮箱继续。</p>}
    <a className="oc-admission-gate__continue" href={entry.loginUrl} onClick={(event) => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault(); admissionApi.signIn(entry.returnTo);
    }}>继续登录</a>
  </section></main>;
}

export function WorkspaceApplication({ shell }: { readonly shell: ComponentType<WorkspaceShellProps> }) {
  const principal = useQuery(probeQueries.principal());
  const refetchPrincipal = principal.refetch;
  const priorAccess = useRef<string | null>(null);
  const accessKey = principal.data?.principal
    ? `${principal.data.principal.id}:${principal.data.principal.permission_revision ?? 0}:${principal.data.principal.access_revision ?? 0}`
    : "anonymous";
  useEffect(() => {
    // Do not treat the first successful principal probe as an identity change.
    if (principal.isPending) return;
    if (priorAccess.current !== null && priorAccess.current !== accessKey) {
      void queryClient.resetQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
    }
    priorAccess.current = accessKey;
  }, [accessKey, principal.isPending]);
  useLayoutEffect(() => {
    const refreshPrincipal = () => {
      // Coalesce simultaneous 401s without replaying unauthorized business queries.
      void refetchPrincipal({ cancelRefetch: false });
    };
    const refreshAll = () => {
      void queryClient.resetQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
      refreshPrincipal();
    };
    const resume = () => { if (document.visibilityState === "visible") refreshAll(); };
    window.addEventListener("cockpit-authentication-required", refreshPrincipal);
    window.addEventListener("cockpit-platform-resume", refreshAll);
    document.addEventListener("visibilitychange", resume);
    return () => { window.removeEventListener("cockpit-authentication-required", refreshPrincipal); window.removeEventListener("cockpit-platform-resume", refreshAll); document.removeEventListener("visibilitychange", resume); };
  }, [refetchPrincipal]);
  if (principal.isPending) return <main className="oc-next-recovery" aria-busy="true"><h1>正在恢复工作面</h1><p>验证服务端会话后继续，不会先显示错误身份。</p></main>;
  if (principal.isError) return <main className="oc-next-recovery"><h1>无法确认当前会话</h1><p>这是连接故障，不是“未登录”。当前位置仍然保留。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button>{getPlatformBridge().capabilities.connectionSettings ? <button type="button" onClick={() => { void getPlatformBridge().openConnection(); }}>连接设置</button> : null}</main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate />;
  const principalScope = `${principal.data.principal?.kind ?? "account"}:${principal.data.principal?.id ?? principal.data.user ?? "anonymous"}`;
  return <PreferencesProvider channel="next" principalScope={principalScope}><WorkspaceUiProvider><ApplicationShell shell={shell} principal={principal.data} onLogout={() => admissionApi.logout()} /></WorkspaceUiProvider></PreferencesProvider>;
}
