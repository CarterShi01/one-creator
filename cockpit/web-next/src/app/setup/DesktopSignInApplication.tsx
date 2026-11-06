import { useEffect, useState } from "react";
import "./device-setup.css";

interface RequestDetail {
  readonly account: { readonly email: string; readonly display_name: string } | null;
  readonly csrf_token: string | null;
  readonly login_url: string | null;
}

export function DesktopSignInApplication() {
  const requestId = new URLSearchParams(window.location.search).get("request") ?? "";
  const [detail, setDetail] = useState<RequestDetail | null>(null);
  const [phase, setPhase] = useState<"loading" | "confirm" | "return" | "error">("loading");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    document.title = "登录 OC 应用 · OC";
    const controller = new AbortController();
    if (!/^[A-Za-z0-9_-]{43}$/.test(requestId)) { setPhase("error"); return; }
    void fetch(`/api/native-auth/request?request=${encodeURIComponent(requestId)}`, {
      credentials: "same-origin", signal: controller.signal, cache: "no-store",
    }).then(async (response) => {
      if (!response.ok) throw new Error("request_unavailable");
      const value = await response.json() as RequestDetail;
      setDetail(value); setPhase("confirm");
    }).catch(() => { if (!controller.signal.aborted) setPhase("error"); });
    return () => controller.abort();
  }, [requestId]);

  const approve = async () => {
    if (busy || !detail?.csrf_token) return;
    setBusy(true);
    try {
      const response = await fetch("/api/native-auth/approve", {
        method: "POST", credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ request_id: requestId, csrf_token: detail.csrf_token }),
      });
      if (!response.ok) throw new Error("approval_failed");
      const value = await response.json() as { redirect_url: string };
      const target = new URL(value.redirect_url);
      if (target.protocol !== "http:" || target.hostname !== "127.0.0.1" || !target.port
          || target.pathname !== "/oc-account/callback" || target.username || target.password || target.hash) {
        throw new Error("invalid_callback");
      }
      setPhase("return");
      window.location.assign(target.toString());
    } catch { setPhase("error"); }
    finally { setBusy(false); }
  };

  return <main className="oc-device-setup"><section className="oc-device-setup__sheet">
    <a className="oc-device-setup__brand" href="/account">OC</a>
    {phase === "loading" ? <header aria-busy="true"><h1>正在确认登录请求…</h1></header> : null}
    {phase === "confirm" && !detail?.account ? <>
      <header><span>登录 OC 应用</span><h1>在浏览器中登录</h1></header>
      <p>登录后还需要确认，才会授权刚刚打开的 OC 应用。你的登录凭据不会交给 Agent。</p>
      {detail?.login_url && /^\/api\/auth\/start\?return_to=/.test(detail.login_url)
        ? <a className="oc-device-setup__login" href={detail.login_url}>登录并继续</a> : <p role="alert">登录暂时不可用。</p>}
    </> : null}
    {phase === "confirm" && detail?.account ? <>
      <header><span>登录 OC 应用</span><h1>允许此应用登录？</h1></header>
      <p>以 {detail.account.display_name || detail.account.email}（{detail.account.email}）登录这台电脑上的 OC。</p>
      <p className="oc-device-setup__note">只有你刚刚在本机 OC 应用中发起登录，才应继续。这不会授权机器执行，也不会改变私有 OC 成员权限。</p>
      <button type="button" onClick={() => void approve()} disabled={busy}>{busy ? "正在授权…" : "确认并返回 OC"}</button>
      <p>不想继续？关闭此页，并在 OC 应用中取消登录。</p>
    </> : null}
    {phase === "return" ? <div role="status"><h1>正在返回 OC</h1><p>请回到发起登录的 OC 应用。可以关闭此页。</p></div> : null}
    {phase === "error" ? <div role="alert"><h1>登录请求未完成</h1><p>请求可能已取消、过期或已使用。请回到 OC 应用重试登录。</p></div> : null}
  </section></main>;
}

export default DesktopSignInApplication;
