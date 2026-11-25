import { useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { F10SettingsAdmission } from "@/floorplans";
import { IdentityBand } from "@/ui";
import { Dialog } from "@/ui/primitives";
import { getPlatformBridge } from "@/platform/runtime";
import type { HostConnection } from "@/platform/connection";
import { systemQueries } from "@/query";
import { useAppUpdate } from "@/app/chrome/app-update";
import "./connection-surface.css";

const CONNECTION_HREF = "/cockpit?v=connection";
const APP_UPDATES_HREF = "/cockpit?v=settings&settings_view=updates";
const HOST_HREF = "/cockpit?v=system";

type Tone = "ok" | "bad" | "wait";
type Confirm = "signout" | "disconnect" | "switch" | "stop";

const AUTH_TEXT: Record<HostConnection["authorization"], string> = {
  signed_in: "已授权", signed_out: "这台电脑还没有授权", waiting: "等你在浏览器里允许", unavailable: "暂时不能确认授权", unknown: "正在确认授权",
};

function hostOf(endpoint: string | null): string | null {
  if (!endpoint) return null;
  try { return new URL(endpoint).host; } catch { return null; }
}

function time(value: string): string {
  const at = new Date(value);
  return Number.isNaN(at.getTime()) ? "—" : at.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

/**
 * 连接: which host this application uses, whether this computer may use it and
 * whether it answers. Three segments, status only; each links to its own page.
 * Nothing here updates anything.
 */
export function ConnectionSurface({ onNavigate }: { readonly onNavigate: (href: string) => void }) {
  const bridge = getPlatformBridge();
  const connection = bridge.connection;
  const { update } = useAppUpdate();
  const hostUpdate = useQuery({ ...systemQueries.update(), enabled: connection !== null });
  const [state, setState] = useState<HostConnection | null>(null);
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    if (!connection) return;
    let active = true;
    const stop = connection.observe((value) => { if (active) setState(value); });
    void connection.read().then((value) => { if (active) setState(value); }, () => { if (active) setFailure("暂时读不到连接状态。"); });
    return () => { active = false; stop(); };
  }, [connection]);

  const frame = (primary: ReactNode, meta: string) => <F10SettingsAdmission label="连接" route={{ canonicalHref: CONNECTION_HREF, restorationKey: "connection-title" }}
    identity={<IdentityBand title="连接" meta={<span>{meta}</span>} />} primary={primary} />;
  if (!connection) return frame(<p className="oc-connection-page__empty">连接只在 OC 应用里有。浏览器里打开的就是你正在访问的这台主机：{window.location.host}。</p>, window.location.host);
  if (!state) return frame(<p className="oc-connection-page__empty" role={failure ? "alert" : "status"}>{failure || "正在读取…"}</p>, "正在读取");

  const local = state.placement === "local";
  const host = hostOf(state.endpoint);
  const hostName = local ? "这台电脑上的 OC" : host ?? "主机";
  const reachable = state.phase === "ready";
  const authorized = state.authorization === "signed_in";
  const appTone: Tone = update?.phase === "error" ? "bad" : update?.phase === "available" || update?.phase === "downloaded" ? "wait" : "ok";
  const linkTone: Tone = authorized && state.compatible !== false ? "ok" : state.authorization === "waiting" || state.authorization === "unknown" ? "wait" : "bad";
  const hostTone: Tone = reachable ? "ok" : state.phase === "offline" || state.phase === "unknown" ? "wait" : "bad";
  const hostVersion = hostUpdate.data?.current_version ?? state.hostVersion;

  const problem = !reachable ? (local
    ? `问题出在主机这一段：这台电脑上的 OC ${state.phase === "stopped" ? "已停止" : "没有回应"}。可以在下面启动它；数据都在。`
    : `问题出在主机这一段：应用${authorized ? "和授权都" : ""}正常，但 ${host ?? "主机"} 没有回应。请确认服务器在运行、网络能访问。可以继续查看上次读到的内容，写入不会提交。`)
    : state.compatible === false ? "问题出在连接这一段：这个应用和主机上的 OC 版本对不上。请把两边都更新到最新版本。"
    : !authorized ? "问题出在连接这一段：这台电脑还没有获准使用这台主机。点「重新授权这台电脑」，在浏览器里允许一次。"
    : update?.phase === "error" ? "问题出在这台电脑这一段：OC 应用上一次更新没有完成，请到应用设置看看。" : "";

  const go = (href: string) => (event: MouseEvent<HTMLAnchorElement>) => { event.preventDefault(); onNavigate(href); };
  const run = (label: string, task: () => Promise<unknown>) => {
    setBusy(true); setNote(`${label}…`);
    void task().then(() => setNote(""), (error: unknown) => setNote(error instanceof Error && error.message ? error.message : `${label}没有完成，请重试。`))
      .finally(() => setBusy(false));
  };
  const confirmText: Record<Confirm, { title: string; body: string; action: string }> = {
    signout: { title: "在这台电脑上退出登录？", body: `这台电脑将不能再访问 ${host ?? "这台主机"}，下次使用需要重新在浏览器里确认。你的 OC 账户、其他设备和所有数据都不受影响。`, action: "退出登录" },
    disconnect: { title: `断开这台电脑与 ${hostName} 的连接？`, body: local ? "这台电脑不再显示这台主机上的 OC。数据完整保留在这台电脑上，可以随时重新开始使用。" : `这台电脑不再连接 ${host ?? "这台主机"}。那边的数据、其他设备和 Agent 都不受影响。`, action: "断开" },
    switch: { title: "换一台主机？", body: `会先断开这台电脑与 ${hostName} 的连接，然后选择另一台。那边的数据不受影响。`, action: "断开并选择" },
    stop: { title: "停止这台电脑上的 OC？", body: "停止后，你的 Agent 和其他设备暂时用不了这台主机。数据不会删除，可以随时再启动。", action: "停止" },
  };
  const accept = (kind: Confirm) => {
    setConfirm(null);
    if (kind === "signout") run("正在退出登录", () => connection.signOut());
    else if (kind === "stop") run("正在停止这台电脑上的 OC", () => connection.stop());
    else run("正在断开", () => connection.disconnect());
  };

  const primary = <section className="oc-connection-page" aria-label="连接状态">
    <div className="oc-connection-page__chain">
      <article className="oc-connection-page__segment" data-tone={appTone} aria-label="这台电脑">
        <h2>这台电脑</h2>
        <strong>OC 应用 {update?.currentVersion ?? ""}</strong>
        <p>{update?.phase === "downloaded" ? `${update.availableVersion} 已准备好，重启即可更新` : update?.phase === "available" ? `${update.availableVersion} 可以更新` : update?.phase === "error" ? "上次更新没有完成" : bridge.updates ? "已是最新" : "—"}</p>
        <a href={APP_UPDATES_HREF} onClick={go(APP_UPDATES_HREF)}>应用设置 ›</a>
      </article>
      <span className="oc-connection-page__wire" data-tone={linkTone === "ok" && hostTone === "ok" ? "ok" : linkTone} aria-hidden />
      <article className="oc-connection-page__segment" data-tone={linkTone} aria-label="连接">
        <h2>连接</h2>
        <strong>{state.compatible === false ? "版本对不上" : AUTH_TEXT[state.authorization]}</strong>
        <p>{local ? "本机直连" : "经 HTTPS 直连，不经过官方"} · {time(state.checkedAt)} 检查</p>
      </article>
      <span className="oc-connection-page__wire" data-tone={hostTone} aria-hidden />
      <article className="oc-connection-page__segment" data-tone={hostTone} aria-label="主机">
        <h2>主机</h2>
        <strong>{hostName}</strong>
        <p>{!reachable ? (state.phase === "stopped" ? "已停止" : "连不上") : local ? `OC ${hostVersion ?? ""} · 随应用更新` : `OC ${hostVersion ?? "—"}${hostUpdate.data?.automatic ? " · 自动更新已开启" : ""}`}</p>
        <a href={HOST_HREF} onClick={go(HOST_HREF)}>主机 › 概览 ›</a>
      </article>
    </div>
    {problem ? <p className="oc-connection-page__problem" role="status">{problem}</p> : null}
    <div className="oc-connection-page__actions">
      {local && reachable ? <button type="button" disabled={busy} data-diagnostic-action="停止这台电脑上的 OC" onClick={() => setConfirm("stop")}>停止这台电脑上的 OC</button> : null}
      {local && !reachable ? <button type="button" className="primary" disabled={busy} data-diagnostic-action="启动这台电脑上的 OC" onClick={() => run("正在启动这台电脑上的 OC", () => connection.start())}>启动这台电脑上的 OC</button> : null}
      {!authorized ? <button type="button" className="primary" disabled={busy || !reachable} data-diagnostic-action="重新授权这台电脑" onClick={() => run("正在打开浏览器", () => connection.reauthorize())}>重新授权这台电脑</button> : null}
      <button type="button" disabled={busy} data-diagnostic-action="换一台主机" onClick={() => setConfirm("switch")}>换一台主机</button>
      <button type="button" className="danger" disabled={busy} data-diagnostic-action="断开" onClick={() => setConfirm("disconnect")}>断开</button>
      {authorized ? <button type="button" className="quiet" disabled={busy} data-diagnostic-action="退出登录" onClick={() => setConfirm("signout")}>在这台电脑上退出登录</button> : null}
      <span className="oc-connection-page__spacer" />
      <button type="button" className="quiet" data-diagnostic-action="复制连接信息" onClick={() => {
        void connection.supportText().then((text) => bridge.copyText(text)).then(() => setNote("连接信息已复制（已脱敏），可以发给支持人员。"), () => setNote("没有复制成功，请重试。"));
      }}>复制连接信息（已脱敏）</button>
    </div>
    {note ? <p className="oc-connection-page__note" role="status" aria-live="polite">{note}</p> : null}
    <p className="oc-connection-page__hint">这里只显示状态。更新 OC 应用在「应用设置」；主机上 OC 的版本在「主机 › 概览」。</p>
    {confirm ? <Dialog open role="alertdialog" title={confirmText[confirm].title} className="oc-connection-page__confirm"
      onOpenChange={(open) => { if (!open) setConfirm(null); }}>
      <h2>{confirmText[confirm].title}</h2>
      <p>{confirmText[confirm].body}</p>
      <div><button type="button" onClick={() => setConfirm(null)}>取消</button>
        <button type="button" className={confirm === "switch" ? "primary" : "danger"} data-diagnostic-action={confirmText[confirm].action} onClick={() => accept(confirm)}>{confirmText[confirm].action}</button></div>
    </Dialog> : null}
  </section>;
  return frame(primary, local ? "这台电脑上的 OC" : host ?? "主机");
}
