import { useBrowserNotificationSettings } from "@/query/notification-settings";

export function NotificationSetup({ targetPath = "/" }: { readonly targetPath?: "/" | "/m" }) {
  const { capabilities, serverSubscription, active, busy, unavailable, message, status, enable, disable, update, test } = useBrowserNotificationSettings(targetPath);
  return <section className="oc-m6-notification-setup" data-active={active || undefined} data-unavailable={(!active && Boolean(unavailable)) || undefined} aria-label="手机通知">
    <header>
      <svg aria-hidden="true" viewBox="0 0 20 20" width="20" height="20"><path d="M5 8.5a5 5 0 0 1 10 0c0 3.2 1.2 4.4 1.8 5H3.2c.6-.6 1.8-1.8 1.8-5ZM8.2 16a1.9 1.9 0 0 0 3.6 0" /></svg>
      <div><h2>关键事项通知</h2><p className={!active && unavailable ? "oc-m6-notification-guide" : undefined}>{status}</p></div>
      {active ? <strong>已开启</strong> : !unavailable ? <button type="button" disabled={busy !== "" || capabilities.isPending} onClick={enable}>{busy === "enable" ? "正在开启…" : "开启通知"}</button> : null}
    </header>
    {active && serverSubscription ? <div className="oc-m6-notification-controls">
      <label>最低级别<select value={serverSubscription.minimum_severity} disabled={busy !== ""} onChange={(event) => update({ minimum_severity: event.target.value === "critical" ? "critical" : "high" })}><option value="high">重要及以上</option><option value="critical">仅紧急</option></select></label>
      <label>静默开始<input type="time" value={serverSubscription.quiet_start} disabled={busy !== ""} onChange={(event) => update({ quiet_start: event.target.value })} /></label>
      <label>静默结束<input type="time" value={serverSubscription.quiet_end} disabled={busy !== ""} onChange={(event) => update({ quiet_end: event.target.value })} /></label>
      {serverSubscription.target_path !== targetPath ? <button type="button" disabled={busy !== ""} onClick={() => update({ target_path: targetPath })}>在此入口接收通知</button> : null}
      <button type="button" disabled={busy !== ""} onClick={test}>{busy === "test" ? "发送中…" : "发送测试通知"}</button>
      <button type="button" disabled={busy !== ""} onClick={disable}>{busy === "disable" ? "关闭中…" : "关闭此设备通知"}</button>
    </div> : null}
    {message ? <p className="oc-m6-notification-result" role="status">{message}</p> : null}
    {active ? <small>通知正文不显示任务详情，点击后进入 OC 查看。紧急或阻塞事项不受静默时段限制。</small> : null}
  </section>;
}
