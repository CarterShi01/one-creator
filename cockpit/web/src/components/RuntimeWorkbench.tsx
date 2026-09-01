/** Cockpit shell for the upstream Omnigent Web UI.
 *
 * This component must stay transport-free: the iframe navigates the browser
 * straight to Omnigent Server.  Adding a Cockpit `/api` relay here would put
 * terminal, file, transcript, and live events back through OC's control plane.
 */

import { useEffect, useState } from "react";
import { navigateWithParams, useSearchParams } from "../url";
import { normalizeWorkbenchUrl, workbenchSessionUrl } from "../workbench-url";
import {
  beginWorkbenchSso,
  hasFreshWorkbenchSso,
  resetWorkbenchSso,
  workbenchSsoEnabled,
} from "../workbench-sso";
import { Button, ErrorState, PageToolbar, StatusBadge, SurfaceHeader } from "../ui";

function configuredUrl(): string | null {
  return normalizeWorkbenchUrl(
    import.meta.env.VITE_OMNIGENT_WORKBENCH_URL,
    import.meta.env.PROD,
    window.location.origin,
  );
}

export function RuntimeWorkbench() {
  const baseUrl = configuredUrl();
  const params = useSearchParams();
  const sessionId = params.get("session");
  const project = params.get("project");
  const task = params.get("task");
  const origin = params.get("origin");
  const lane = params.get("lane");
  const url = baseUrl ? workbenchSessionUrl(baseUrl, sessionId) : null;
  const ssoNeeded = workbenchSsoEnabled() && !hasFreshWorkbenchSso();
  const [reload, setReload] = useState(0);
  const [navigation, setNavigation] = useState<"loading" | "loaded" | "slow">("loading");

  useEffect(() => {
    if (!baseUrl || !url || !ssoNeeded) return;
    beginWorkbenchSso();
  }, [baseUrl, url, ssoNeeded]);

  useEffect(() => {
    if (ssoNeeded) return;
    setNavigation("loading");
    const timeout = window.setTimeout(() => setNavigation((value) => (
      value === "loading" ? "slow" : value
    )), 12_000);
    return () => window.clearTimeout(timeout);
  }, [url, reload, ssoNeeded]);

  if (!baseUrl || !url) {
    return (
      <section className="oc-page" aria-label="执行台">
        <ErrorState title="执行台尚未配置" description="请为 Cockpit 配置浏览器可直接访问的执行服务公共 origin，不能填 OC App 或 Panel 地址。" />
      </section>
    );
  }

  if (ssoNeeded) {
    return (
      <section className="flex h-full min-h-[32rem] flex-col" aria-label="执行台">
        <SurfaceHeader title="执行台" description="正在建立你的执行现场，完成后会自动回到这里。" />
        <div className="ui-workbench-handoff flex min-h-0 flex-1 items-center justify-center p-6">
          <div className="ui-workbench-handoff__card" role="status" aria-live="polite">
            <span className="oc-eyebrow">Secure handoff</span>
            <h2>正在接入执行现场</h2>
            <p>当前 Session 和任务位置已经保留，无需再次输入账号或密码。</p>
            <div className="ui-workbench-handoff__track" aria-hidden="true"><span /></div>
          </div>
        </div>
      </section>
    );
  }

  const runtimeHost = new URL(baseUrl).host;
  const retry = () => setReload((value) => value + 1);
  const reconnect = () => {
    resetWorkbenchSso();
    beginWorkbenchSso();
  };
  const statusLabel = navigation === "loaded"
    ? "入口已载入"
    : navigation === "slow"
      ? "连接较慢"
      : "正在连接";

  return (
    <section className="flex h-full min-h-[32rem] flex-col" aria-label="执行台">
      <SurfaceHeader title="执行台" description="浏览器直连 Omnigent 工作现场；终端、文件和运行流量不经过 Cockpit 控制面。" />
      <PageToolbar label="执行台工具栏" leading={<div className="min-w-0">
          <strong className="block text-sm">执行现场</strong>
          <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>由上游执行服务提供；终端、文件与运行流量不经过 OC App</p>
          {sessionId && url !== baseUrl && (
            <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>已打开相关 Session</p>
          )}
        </div>} trailing={<>
          <StatusBadge tone={navigation === "loaded" ? "success" : navigation === "slow" ? "warning" : "info"}>
            <span className="mono" title={`浏览器直连 ${runtimeHost}`} aria-live="polite">{statusLabel} · {runtimeHost}</span>
          </StatusBadge>
          {navigation === "slow" && (
            <><Button size="small" onPress={retry}>重试</Button><Button size="small" onPress={reconnect}>重新接入</Button></>
          )}
          <a className="ui-button ui-button--secondary ui-button--small" href={url} target="_blank" rel="noopener noreferrer">
            独立打开
          </a>
        </>} />
      {project && task && <div className="flex flex-wrap items-center gap-2 border-b px-3 py-2 text-xs"
        style={{ borderColor: "var(--line)", background: "var(--surface)" }}>
        <span>Project {project} · Task #{task} · {origin === "automation" ? "自动" : "人工"}
          {lane ? ` · ${lane}` : ""}</span>
        <Button size="small" onPress={() => navigateWithParams({
          v: "map", kind: "projects", obj: `project:${project}`, ptab: "work", task,
        })}>返回 Task</Button>
      </div>}
      <iframe
        key={`${url}:${reload}`}
        className="ui-workbench-frame min-h-0 flex-1 bg-white"
        src={url}
        title="执行台"
        onLoad={() => setNavigation("loaded")}
        allow="clipboard-read; clipboard-write; fullscreen"
        sandbox="allow-downloads allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts"
        referrerPolicy="strict-origin"
      />
      <p className="sr-only" aria-live="polite">
        {navigation === "loaded"
          ? "执行台页面入口已经载入。"
          : navigation === "slow"
            ? "执行台页面连接较慢，可以重试或独立打开。"
            : "正在连接执行台页面。"}
      </p>
    </section>
  );
}
