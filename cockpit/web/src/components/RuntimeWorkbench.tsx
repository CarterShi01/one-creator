/** Cockpit shell for the upstream Omnigent Web UI.
 *
 * This component must stay transport-free: the iframe navigates the browser
 * straight to Omnigent Server.  Adding a Cockpit `/api` relay here would put
 * terminal, file, transcript, and live events back through OC's control plane.
 */

import { useEffect, useState } from "react";
import { useSearchParams } from "../url";
import { normalizeWorkbenchUrl, workbenchSessionUrl } from "../workbench-url";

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
  const [reload, setReload] = useState(0);
  const [navigation, setNavigation] = useState<"loading" | "loaded" | "slow">("loading");

  useEffect(() => {
    setNavigation("loading");
    const timeout = window.setTimeout(() => setNavigation((value) => (
      value === "loading" ? "slow" : value
    )), 12_000);
    return () => window.clearTimeout(timeout);
  }, [url, reload]);

  if (!baseUrl || !url) {
    return (
      <section className="oc-page" aria-labelledby="runtime-title">
        <h1 id="runtime-title" className="oc-page-title">Omnigent 工作台尚未配置</h1>
        <p className="oc-muted">
          为 Cockpit Web 构建设置 VITE_OMNIGENT_WORKBENCH_URL。这个地址必须是浏览器可直接访问的
          Omnigent Server 公共 origin，不能填 OC App 或 Panel 地址。
        </p>
      </section>
    );
  }

  const runtimeHost = new URL(baseUrl).host;
  const retry = () => setReload((value) => value + 1);
  const statusLabel = navigation === "loaded"
    ? "入口已载入"
    : navigation === "slow"
      ? "连接较慢"
      : "正在连接";

  return (
    <section className="flex h-full min-h-[32rem] flex-col" aria-labelledby="runtime-title">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2"
        style={{ borderColor: "var(--line)" }}>
        <div className="min-w-0">
          <h1 id="runtime-title" className="m-0 text-sm font-semibold">Omnigent 工作台</h1>
          <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
            当前页面由 Omnigent Server 提供；运行流量不经过 OC App
          </p>
          {sessionId && url !== baseUrl && (
            <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
              已打开相关 Session
            </p>
          )}
          <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
            首次使用或登录循环时，请先独立打开完成登录；生产应部署为 Cockpit 的同站 HTTPS sibling
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <span
            className="mono rounded-full border px-2 py-1 text-[10px]"
            style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
            title={`浏览器直连 ${runtimeHost}`}
            aria-live="polite"
          >
            {statusLabel} · {runtimeHost}
          </span>
          {navigation === "slow" && (
            <button className="oc-btn" type="button" onClick={retry}>重试</button>
          )}
          <a className="oc-btn" href={url} target="_blank" rel="noopener noreferrer">
            独立打开
          </a>
        </div>
      </header>
      {project && task && <div className="flex flex-wrap items-center gap-2 border-b px-3 py-2 text-xs"
        style={{ borderColor: "var(--line)", background: "var(--surface)" }}>
        <span>Project {project} · Task #{task} · {origin === "automation" ? "自动" : "人工"}
          {lane ? ` · ${lane}` : ""}</span>
        <button type="button" className="oc-btn" onClick={() => {
          const next = new URL(window.location.href);
          next.search = "";
          next.searchParams.set("v", "map"); next.searchParams.set("kind", "projects");
          next.searchParams.set("obj", `project:${project}`); next.searchParams.set("ptab", "work");
          window.history.pushState({}, "", next); window.dispatchEvent(new PopStateEvent("popstate"));
        }}>返回 Task</button>
      </div>}
      <iframe
        key={`${url}:${reload}`}
        className="min-h-0 flex-1 border-0 bg-white"
        src={url}
        title="Omnigent 工作台"
        onLoad={() => setNavigation("loaded")}
        allow="clipboard-read; clipboard-write; fullscreen"
        sandbox="allow-downloads allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts"
        referrerPolicy="strict-origin"
      />
      <p className="sr-only" aria-live="polite">
        {navigation === "loaded"
          ? "Omnigent 页面入口已经载入，登录和服务状态以嵌入页面为准。"
          : navigation === "slow"
            ? "Omnigent 页面连接较慢，可以重试或独立打开。"
            : "正在连接 Omnigent 页面。"}
      </p>
    </section>
  );
}
