import { useEffect, useState, type ReactNode } from "react";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { F10SettingsAdmission } from "@/floorplans";
import { IdentityBand, PageTabs } from "@/ui";
import { Dialog } from "@/ui/primitives";
import { getPlatformBridge } from "@/platform/runtime";
import type { DesktopStatus } from "@/platform/desktop";
import type { DiagnosticSnapshot } from "@/platform/diagnostics";
import type { AppUpdateState } from "@/platform/app-updates";
import { useAppUpdate } from "@/app/chrome/app-update";
import { AppearanceSettings } from "./appearance-settings";
import "./app-settings.css";

import type { AppSettingsTab } from "@/app/chrome/app-pages";
export type { AppSettingsTab };

export function appSettingsHref(tab?: AppSettingsTab): string {
  return `/cockpit?v=settings${tab ? `&settings_view=${tab}` : ""}`;
}

const TAB_LABELS: Record<AppSettingsTab, string> = { general: "通用", appearance: "外观", updates: "关于与更新", diagnostics: "诊断" };

/** The tabs this platform has: a browser has only 外观. */
export function appSettingsTabs(): readonly AppSettingsTab[] {
  const bridge = getPlatformBridge();
  return [
    ...(bridge.desktop ? ["general" as const] : []),
    "appearance" as const,
    ...(bridge.updates ? ["updates" as const] : []),
    ...(bridge.diagnostics || bridge.connection ? ["diagnostics" as const] : []),
  ];
}

/** The name this page goes by on this platform: 应用设置 in the installed application, 外观 in a browser. */
export function appSettingsLabel(): string {
  return appSettingsTabs().length > 1 ? "应用设置" : "外观";
}

function Row({ title, hint, children }: { readonly title: string; readonly hint?: ReactNode; readonly children: ReactNode }) {
  return <div className="oc-app-settings__row">
    <div className="oc-app-settings__label"><strong>{title}</strong>{hint ? <span>{hint}</span> : null}</div>
    <div className="oc-app-settings__control">{children}</div>
  </div>;
}

/** 通用: system notifications, the summon shortcut and what closing the window does. */
function GeneralSettings() {
  const desktop = getPlatformBridge().desktop;
  const [status, setStatus] = useState<DesktopStatus | null>(null);
  const [shortcut, setShortcut] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const mac = /Mac/.test(navigator.platform);
  useEffect(() => {
    if (!desktop) return;
    let active = true;
    const stop = desktop.observe((value) => { if (active) setStatus(value); });
    void desktop.state().then((value) => {
      if (!active) return;
      setStatus(value);
      setShortcut(value.shortcut.accelerator.replace("CommandOrControl", mac ? "Cmd" : "Ctrl").replace("Control", "Ctrl").replace("Command", "Cmd"));
    }, () => { if (active) setError("暂时读不到这台电脑上的应用设置，请重试。"); });
    return () => { active = false; stop(); };
  }, [desktop, mac]);
  if (!desktop) return <p className="oc-app-settings__empty">这些设置只在 OC 应用里有。</p>;
  if (!status) return <p className="oc-app-settings__empty" role={error ? "alert" : "status"}>{error || "正在读取…"}</p>;
  const act = async (operation: () => Promise<DesktopStatus>) => {
    setBusy(true); setError("");
    try { setStatus(await operation()); }
    catch {
      setError("没有改成，请看下面的提示后重试。");
      try { setStatus(await desktop.state()); } catch { /* the message above stays */ }
    } finally { setBusy(false); }
  };
  return <section className="oc-app-settings" aria-label="通用">
    <Row title="登录时启动" hint="登录这台电脑后在后台启动 OC，继续接收通知；托管是否自动恢复仍由托管设置单独决定。">
      <label className="oc-app-settings__check"><input type="checkbox" checked={status.autostart.enabled} disabled={busy || !status.autostart.supported}
        onChange={(event) => { const autostart = event.target.checked; void act(() => desktop.configure({ autostart })); }} />登录后自动启动 OC</label>
      {!status.autostart.supported ? <p role="status">这台电脑的系统暂不支持由 OC 管理登录启动。</p> : null}
      {status.autostart.error ? <p role="alert">{status.autostart.error}</p> : null}
    </Row>
    <Row title="系统通知" hint="OC 不在前台时，提示需要你处理的消息；不显示正文，点击直达那条消息。">
      <label className="oc-app-settings__check"><input type="checkbox" checked={status.notifications.enabled} disabled={busy || !status.notifications.supported}
        onChange={(event) => { const enabled = event.target.checked; void act(() => desktop.configure({ notifications: enabled })); }} />启用系统通知</label>
      <button type="button" disabled={busy || !status.notifications.supported || !status.notifications.enabled} data-diagnostic-action="发送测试通知" onClick={() => {
        setError(""); void desktop.notify().then((value) => { if (!value.shown) setError("系统通知没有显示出来，请检查系统的通知设置。"); },
          () => setError("测试通知没有完成，请检查系统的通知设置。"));
      }}>发送测试通知</button>
      {!status.notifications.supported ? <p role="status">这台电脑的系统不支持桌面通知。</p> : null}
      {status.notifications.error ? <p role="alert">{status.notifications.error}</p> : null}
    </Row>
    <Row title="全局唤起" hint="在任何地方按下这组键，回到 OC。">
      <form className="oc-app-settings__inline" onSubmit={(event) => { event.preventDefault(); void act(() => desktop.configure({ shortcut })); }}>
        <input aria-label="唤起快捷键" value={shortcut} maxLength={80} onChange={(event) => setShortcut(event.target.value)} placeholder={mac ? "Cmd+Shift+Space" : "Ctrl+Shift+Space"} />
        <button type="submit" disabled={busy || !shortcut.trim()} data-diagnostic-action="保存快捷键">保存快捷键</button>
      </form>
      <p role="status">{status.shortcut.registered ? "快捷键已生效。" : "快捷键尚未生效。"}</p>
      {status.shortcut.error ? <p role="alert">{status.shortcut.error}</p> : null}
    </Row>
    <Row title="关闭窗口后" hint="关闭窗口时可以选择留在后台接收通知；完全退出 OC 应用后不再接收。">
      <p>每次关闭窗口时，OC 会问你一次。</p>
    </Row>
    {status.storageError ? <p role="alert">{status.storageError}</p> : null}
    {error ? <p role="alert">{error}</p> : null}
  </section>;
}

function lastUpdateLine(update: AppUpdateState): ReactNode {
  const last = update.lastUpdate;
  if (!last) return null;
  switch (last.status) {
    case "accepted": return <p className="oc-app-settings__ok">上次更新到 {last.candidateVersion} 已通过健康检查，数据和登录都保留了。</p>;
    case "rolled-back": return <p role="alert">上次的 {last.candidateVersion} 没有通过健康检查，已自动回到 {last.rollbackVersion}。</p>;
    case "interrupted": return <p role="alert">上次更新被打断（例如注销或关机），已回到 {last.rollbackVersion}，可以重新更新。</p>;
    case "rollback-failed": return <p role="alert">上次更新和自动回滚都没有完成。请先不要继续更新，到「诊断」导出日志发给我们。</p>;
    case "failed": return <p role="alert">上次更新在改动当前安装前就安全停下了：{last.failure ?? "前置检查没有通过"}</p>;
    default: return <p role="alert">上次更新没有留下完成记录，请先看看当前版本是否正常。</p>;
  }
}

/** 关于与更新: this application's version and its one updater (also shown on the first-run screen when the workspace cannot open). */
export function UpdateSettings() {
  const bridge = getPlatformBridge();
  const { update, setUpdate } = useAppUpdate();
  const [working, setWorking] = useState(false);
  if (!bridge.updates) return <p className="oc-app-settings__empty">只有装在 Windows 或 macOS 上的 OC 应用可以在这里更新。</p>;
  const updates = bridge.updates;
  const act = async (task: () => Promise<AppUpdateState>) => {
    if (working) return;
    setWorking(true);
    try { setUpdate(await task()); } catch { /* the native state carries a safe sentence for the person */ }
    finally { setWorking(false); }
  };
  const phase = update?.phase ?? "idle";
  return <section className="oc-app-settings" aria-label="关于与更新">
    {phase === "available" || phase === "downloading" || phase === "downloaded" ? <div className="oc-app-settings__card" data-tone="attention">
      <div><strong>{phase === "downloaded" ? `OC 应用 ${update?.availableVersion} 已准备好` : `OC 应用 ${update?.availableVersion} 可以更新`}</strong>
        <UpdateImpact />
        {update?.releaseNotes.length ? <ul>{update.releaseNotes.map((note) => <li key={note}>{note}</li>)}</ul> : null}
        {phase === "downloading" ? <p role="status">正在下载并校验：{Math.round((update?.progress ?? 0) * 100)}%</p> : null}
        {phase === "downloaded" ? <p className="oc-app-settings__ok">安装包已通过发布签名、文件大小和 SHA-256 校验。</p> : null}
        {update?.rollbackIssue ? <p role="alert">暂时不能更新：{update.rollbackIssue}</p> : null}</div>
      {phase === "available" ? <button type="button" className="primary" disabled={working} data-diagnostic-action="下载更新" onClick={() => { void act(() => updates.download()); }}>下载更新</button> : null}
      {phase === "downloaded" ? <button type="button" className="primary" disabled={working || !update?.rollbackReady} data-diagnostic-action="重启并更新" onClick={() => { void act(() => updates.install()); }}>重启并更新</button> : null}
    </div> : null}
    <div className="oc-app-settings__card">
      <div><strong>OC 应用 {update?.currentVersion ?? "…"} · 这台电脑</strong>
        <p role="status" aria-live="polite">{phase === "checking" ? "正在检查官网版本…"
          : phase === "up-to-date" ? "已是最新版本"
          : phase === "installing" ? "正在关闭 OC 应用并安装更新…"
          : phase === "unsupported" ? update?.notice ?? "这台电脑的系统暂时没有可用的更新安装包。"
          : phase === "error" ? "这次更新没有完成" : "会在后台自动检查"}</p>
        {update?.error ? <p role="alert">{update.error}</p> : null}
        {update?.notice && phase !== "unsupported" ? <p>{update.notice}</p> : null}
        {update ? lastUpdateLine(update) : null}</div>
      {["idle", "up-to-date", "error"].includes(phase)
        ? <button type="button" disabled={working} data-diagnostic-action="检查更新" onClick={() => { void act(() => updates.check()); }}>检查更新</button> : null}
    </div>
    <p className="oc-app-settings__note">更新只从 OC 官网获取，校验发布签名、文件大小和 SHA-256 后才安装。这里只更新这台电脑上的 OC 应用；主机上的 OC 在「主机 › 概览」自动更新。</p>
  </section>;
}

/** What restarting for an update touches, for an OC on this computer or on another host. */
function UpdateImpact() {
  const connection = getPlatformBridge().connection;
  const [placement, setPlacement] = useState<{ local: boolean; host: string | null } | null>(null);
  useEffect(() => {
    if (!connection) return;
    let active = true;
    void connection.read().then((value) => {
      if (!active) return;
      let host: string | null = null;
      try { host = value.endpoint ? new URL(value.endpoint).host : null; } catch { host = null; }
      setPlacement({ local: value.placement === "local", host });
    }, () => undefined);
    return () => { active = false; };
  }, [connection]);
  if (placement?.local) return <p>重启会同时更新这台电脑上的 OC。重启期间 Agent 和其他设备暂时用不了，项目、账户和连接都会保留。</p>;
  return <p>重启只影响这台电脑上的 OC 应用。{placement?.host ? `${placement.host} 上的 OC` : "你连接的主机"}不会被更新，也不会中断。</p>;
}

/**
 * 诊断: this computer's application log, and getting ready to uninstall.
 * Also shown on the first-run screen (without the uninstall row, which that screen has itself),
 * because logs matter most when the Workspace cannot open.
 */
export function DiagnosticsSettings({ uninstall: offerUninstall = true }: { readonly uninstall?: boolean } = {}) {
  const bridge = getPlatformBridge();
  const diagnostics = bridge.diagnostics;
  const [snapshot, setSnapshot] = useState<DiagnosticSnapshot | null>(null);
  const [operationId, setOperationId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [uninstall, setUninstall] = useState<"idle" | "confirm" | "busy">("idle");
  const [uninstallNote, setUninstallNote] = useState("");
  const act = async (action: () => Promise<DiagnosticSnapshot | void>) => {
    setBusy(true); setError("");
    try { const result = await action(); if (result) setSnapshot(result); }
    catch { setError("诊断操作没有完成，请检查数据目录权限后重试。"); }
    finally { setBusy(false); }
  };
  useEffect(() => { if (diagnostics) void act(() => diagnostics.read()); }, [diagnostics]);
  return <section className="oc-app-settings" aria-label="诊断">
    {diagnostics ? <Row title="本机日志" hint="只保存在这台电脑上，不含输入的文字、文件内容或凭证，不会自动上传。最多保留 7 天或 20 MB。">
      <fieldset className="oc-app-settings__log-controls" disabled={busy}>
        <label className="oc-app-settings__check"><input type="checkbox" checked={snapshot?.enabled ?? true} onChange={(event) => { void act(() => diagnostics.setEnabled(event.target.checked)); }} />记录操作日志</label>
        <form className="oc-app-settings__inline" onSubmit={(event) => { event.preventDefault(); void act(() => diagnostics.read(operationId.trim() || null)); }}>
          <input aria-label="按操作号筛选" value={operationId} onChange={(event) => setOperationId(event.target.value)} placeholder="操作号，留空显示最近 500 条" />
          <button type="submit" data-diagnostic-action="刷新日志">刷新日志</button>
        </form>
        <span className="oc-app-settings__buttons">
          <button type="button" data-diagnostic-action="导出诊断日志" onClick={() => { void act(async () => { await diagnostics.export(); }); }}>导出诊断日志</button>
          <button type="button" data-diagnostic-action="清空日志" onClick={() => setConfirmClear(true)}>清空日志</button>
        </span>
      </fieldset>
      {error || snapshot?.error ? <p role="alert">{error || snapshot?.error}</p> : null}
      <pre className="oc-app-settings__log" role="region" tabIndex={0} aria-label="只读操作日志" aria-busy={busy}>{snapshot?.records.map((record) => JSON.stringify(record)).join("\n") || "暂无日志。"}</pre>
    </Row> : null}
    <Row title="应用信息">
      <dl className="oc-app-settings__facts">
        <dt>操作系统</dt><dd>{navigator.platform || "未知"}</dd>
        <dt>界面语言</dt><dd>{navigator.language}</dd>
      </dl>
    </Row>
    {bridge.connection && offerUninstall ? <Row title="卸载前准备" hint="只清理这个应用的连接设置；你的项目数据始终保留。">
      {uninstall === "idle" ? <button type="button" className="danger" data-diagnostic-action="准备卸载" onClick={() => setUninstall("confirm")}>准备卸载</button> : null}
      {uninstallNote ? <p role="status">{uninstallNote}</p> : null}
    </Row> : null}
    <Dialog open={confirmClear} title="清空这台电脑上的诊断日志？" role="alertdialog" onOpenChange={(open) => { if (!busy) setConfirmClear(open); }}>
      <p>清空后无法恢复。其他设备和主机上的记录不受影响。</p>
      <button type="button" disabled={busy} onClick={() => setConfirmClear(false)}>取消</button>
      <button type="button" disabled={busy} data-diagnostic-action="清空日志" onClick={() => { if (diagnostics) void act(async () => { const result = await diagnostics.clear(); setConfirmClear(false); return result; }); }}>清空日志</button>
    </Dialog>
    <Dialog open={uninstall !== "idle"} title="准备卸载这台电脑上的 OC 应用？" role="alertdialog" onOpenChange={(open) => { if (!open && uninstall !== "busy") setUninstall("idle"); }}>
      <p>会清理这个应用的连接设置，之后可以在系统里移除 OC 应用。你的项目数据、OC 账户和主机都不受影响。</p>
      <button type="button" disabled={uninstall === "busy"} onClick={() => setUninstall("idle")}>取消</button>
      <button type="button" className="danger" disabled={uninstall === "busy"} data-diagnostic-action="准备卸载" onClick={() => {
        const connection = bridge.connection;
        if (!connection) return;
        setUninstall("busy");
        void connection.prepareUninstall().then((result) => setUninstallNote(result.message), (failure: unknown) =>
          setUninstallNote(failure instanceof Error && failure.message ? failure.message : "没有完成，请重试。")).finally(() => setUninstall("idle"));
      }}>准备卸载</button>
    </Dialog>
  </section>;
}

/**
 * 应用设置: settings of this OC application on this computer. A browser shows 外观 only.
 * Nothing here changes the host.
 */
export function AppSettingsSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const tabs = appSettingsTabs();
  const requested = route.params.settings_view as AppSettingsTab | undefined;
  const current: AppSettingsTab = requested && tabs.includes(requested) ? requested : tabs[0]!;
  const label = appSettingsLabel();
  const navigation = tabs.length > 1 ? <PageTabs label={label} level="view" current={current} onNavigate={onNavigate}
    items={tabs.map((tab) => ({ id: tab, label: TAB_LABELS[tab], href: appSettingsHref(tab) }))} /> : null;
  const missing = requested && !tabs.includes(requested)
    ? <p className="oc-app-settings__missing" role="status">{requested === "updates"
      ? getPlatformBridge().kind === "desktop" ? "这台电脑的系统没有应用内更新；请从 OC 官网下载新版本。" : "请在 OC 应用里管理应用更新。"
      : "这部分设置只在 OC 应用里有。"}</p> : null;
  return <F10SettingsAdmission label={label} route={{ canonicalHref: appSettingsHref(current), restorationKey: "app-settings-title" }}
    identity={<IdentityBand title={label} meta={<span>只影响这台电脑</span>} />}
    tertiaryNavigation={navigation}
    primary={<div className="oc-app-settings__page">{missing}
      {current === "general" ? <GeneralSettings />
        : current === "appearance" ? <AppearanceSettings />
        : current === "updates" ? <UpdateSettings />
        : <DiagnosticsSettings />}</div>} />;
}
