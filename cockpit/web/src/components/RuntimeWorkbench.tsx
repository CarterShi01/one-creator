/** Cockpit shell for the upstream Omnigent Web UI.
 *
 * This component must stay transport-free: the iframe navigates the browser
 * straight to Omnigent Server.  Adding a Cockpit `/api` relay here would put
 * terminal, file, transcript, and live events back through OC's control plane.
 */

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
  if (!baseUrl) {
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
  const sessionId = params.get("session");
  const url = workbenchSessionUrl(baseUrl, sessionId);

  return (
    <section className="flex h-full min-h-[32rem] flex-col" aria-labelledby="runtime-title">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2"
        style={{ borderColor: "var(--line)" }}>
        <div>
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
        <a className="oc-btn" href={url} target="_blank" rel="noopener noreferrer">
          独立打开
        </a>
      </header>
      <iframe
        className="min-h-0 flex-1 border-0 bg-white"
        src={url}
        title="Omnigent 工作台"
        allow="clipboard-read; clipboard-write; fullscreen"
        sandbox="allow-downloads allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts"
        referrerPolicy="strict-origin"
      />
    </section>
  );
}
