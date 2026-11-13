import { useBrowserNotificationSettings } from "@/query/notification-settings";

export function MobileNotifications() {
  const settings = useBrowserNotificationSettings("/m");
  return <section className="oc-mobile-next__notifications" aria-label="手机通知">
    <h2>关键事项通知</h2><p>{settings.status}</p>
    {!settings.active && !settings.unavailable ? <button type="button" disabled={!!settings.busy || settings.capabilities.isPending} onClick={settings.enable}>开启通知</button> : null}
    {settings.active && settings.serverSubscription ? <>
      <label>提醒级别<select value={settings.serverSubscription.minimum_severity} disabled={!!settings.busy}
        onChange={(event) => settings.update({ minimum_severity: event.target.value === "critical" ? "critical" : "high" })}>
        <option value="high">重要及以上</option><option value="critical">仅紧急</option>
      </select></label>
      <label>静默开始<input type="time" value={settings.serverSubscription.quiet_start} disabled={!!settings.busy}
        onChange={(event) => settings.update({ quiet_start: event.target.value })} /></label>
      <label>静默结束<input type="time" value={settings.serverSubscription.quiet_end} disabled={!!settings.busy}
        onChange={(event) => settings.update({ quiet_end: event.target.value })} /></label>
      {settings.serverSubscription.target_path !== "/m" ? <button disabled={!!settings.busy} onClick={() => settings.update({ target_path: "/m" })}>在手机入口接收通知</button> : null}
      <div className="oc-mobile-next__actions"><button disabled={!!settings.busy} onClick={settings.test}>发送测试通知</button><button disabled={!!settings.busy} onClick={settings.disable}>关闭此设备通知</button></div>
    </> : null}
    {settings.message ? <p role="status">{settings.message}</p> : null}
    <small>使用浏览器现有推送渠道；不新增通知中转。iPhone 需先添加到主屏幕。</small>
  </section>;
}
