import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { notificationsApi, type NotificationSubscriptionSummary } from "@/query";

const DEVICE_KEY = "oc.notifications.device-subscription";

function applicationKey(value: string): Uint8Array<ArrayBuffer> {
  const padded = value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - value.length % 4) % 4);
  const raw = window.atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
  return bytes;
}

function standalone(): boolean {
  return window.matchMedia("(display-mode: standalone)").matches
    || Boolean((navigator as Navigator & { standalone?: boolean }).standalone);
}

function sameApplicationKey(subscription: PushSubscription, expected: Uint8Array<ArrayBuffer>): boolean {
  const current = subscription.options.applicationServerKey;
  if (!current) return true;
  const bytes = new Uint8Array(current);
  return bytes.length === expected.length && bytes.every((value, index) => value === expected[index]);
}

function iosDevice(): boolean {
  return /iPad|iPhone|iPod/.test(navigator.userAgent)
    || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

export function NotificationSetup({ targetPath = "/" }: { readonly targetPath?: "/" | "/m" }) {
  const client = useQueryClient();
  const capabilities = useQuery({ queryKey: ["notifications", "capabilities"], queryFn: ({ signal }) => notificationsApi.capabilities(signal), staleTime: 60_000 });
  const subscriptions = useQuery({ queryKey: ["notifications", "subscriptions"], queryFn: ({ signal }) => notificationsApi.subscriptions(signal), staleTime: 10_000 });
  const [deviceId, setDeviceId] = useState(() => localStorage.getItem(DEVICE_KEY) ?? "");
  const [browserSubscription, setBrowserSubscription] = useState<PushSubscription | null>(null);
  const [busy, setBusy] = useState<"" | "enable" | "disable" | "save" | "test">("");
  const [message, setMessage] = useState("");
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window
    && typeof Notification.requestPermission === "function";
  const needsHomeScreenInstall = iosDevice() && !standalone();
  const serverSubscription = useMemo(() => subscriptions.data?.subscriptions.find((row) => row.subscription_id === deviceId), [deviceId, subscriptions.data]);
  const active = Boolean(browserSubscription && serverSubscription?.enabled);

  useEffect(() => {
    if (!supported) return;
    void navigator.serviceWorker.ready.then((registration) => registration.pushManager.getSubscription()).then(setBrowserSubscription).catch(() => undefined);
  }, [supported]);

  useEffect(() => {
    if (!serverSubscription || serverSubscription.target_path === targetPath) return;
    void notificationsApi.update(serverSubscription.subscription_id, { target_path: targetPath })
      .then(() => client.invalidateQueries({ queryKey: ["notifications", "subscriptions"] }))
      .catch(() => undefined);
  }, [client, serverSubscription, targetPath]);

  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["notifications", "subscriptions"] });
  };

  const enable = async () => {
    if (!supported || !capabilities.data?.configured || !capabilities.data.public_key) return;
    setBusy("enable"); setMessage("");
    try {
      const permission = Notification.permission === "default" ? await Notification.requestPermission() : Notification.permission;
      if (permission !== "granted") throw new Error("没有获得通知权限；你可以稍后再次点击开启。");
      const registration = await navigator.serviceWorker.ready;
      const expectedKey = applicationKey(capabilities.data.public_key);
      let existing = await registration.pushManager.getSubscription();
      if (existing && !sameApplicationKey(existing, expectedKey)) {
        await existing.unsubscribe();
        existing = null;
      }
      const selected = existing ?? await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: expectedKey });
      const result = await notificationsApi.subscribe(selected.toJSON(), Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC", targetPath);
      if (deviceId && deviceId !== result.subscription.subscription_id) {
        await notificationsApi.remove(deviceId).catch(() => undefined);
      }
      localStorage.setItem(DEVICE_KEY, result.subscription.subscription_id);
      setDeviceId(result.subscription.subscription_id); setBrowserSubscription(selected);
      await refresh(); setMessage("这台设备已连接关键事项通知。");
    } catch (error) {
      setMessage(Notification.permission === "denied" ? "通知权限已被关闭，请到系统设置中允许 OC 发送通知。" : error instanceof Error ? error.message : "无法开启通知。");
    } finally { setBusy(""); }
  };

  const disable = async () => {
    if (!serverSubscription) return;
    setBusy("disable"); setMessage("");
    try {
      await notificationsApi.remove(serverSubscription.subscription_id);
      await browserSubscription?.unsubscribe();
      localStorage.removeItem(DEVICE_KEY); setDeviceId(""); setBrowserSubscription(null);
      await refresh(); setMessage("这台设备的通知已关闭。");
    } catch (error) { setMessage(error instanceof Error ? error.message : "无法关闭通知。"); }
    finally { setBusy(""); }
  };

  const update = async (changes: Partial<NotificationSubscriptionSummary>) => {
    if (!serverSubscription) return;
    setBusy("save"); setMessage("");
    try { await notificationsApi.update(serverSubscription.subscription_id, changes); await refresh(); setMessage("通知偏好已保存。"); }
    catch (error) { setMessage(error instanceof Error ? error.message : "无法保存通知偏好。"); }
    finally { setBusy(""); }
  };

  const test = async () => {
    if (!serverSubscription) return;
    setBusy("test"); setMessage("");
    try {
      const result = await notificationsApi.test(serverSubscription.subscription_id);
      setMessage(result.delivered ? "测试通知已发出，请查看通知中心。" : "推送服务没有确认送达，请稍后重试。");
    } catch (error) { setMessage(error instanceof Error ? error.message : "测试通知发送失败。"); }
    finally { setBusy(""); }
  };

  const unavailable = !supported ? "这个浏览器不支持系统通知。"
    : needsHomeScreenInstall ? "在 iPhone Safari 中点“分享 → 添加到主屏幕”，再从主屏幕打开，就能开启通知。"
    : capabilities.isError ? "暂时无法确认这个 OC 的通知功能，稍后再试。"
    : capabilities.data && !capabilities.data.configured ? "这个 OC 还没有启用手机通知，需要管理员在服务器上配置后才能使用。" : "";
  const status = active ? "这台设备会收到阻塞、紧急和重要事项的提醒。" : unavailable || "离开 OC 后，仍能收到需要你处理的关键事项。";
  return <section className="oc-m6-notification-setup" data-active={active || undefined} data-unavailable={(!active && Boolean(unavailable)) || undefined} aria-label="手机通知">
    <header>
      <svg aria-hidden="true" viewBox="0 0 20 20" width="20" height="20"><path d="M5 8.5a5 5 0 0 1 10 0c0 3.2 1.2 4.4 1.8 5H3.2c.6-.6 1.8-1.8 1.8-5ZM8.2 16a1.9 1.9 0 0 0 3.6 0" /></svg>
      <div><h2>关键事项通知</h2><p className={!active && unavailable ? "oc-m6-notification-guide" : undefined}>{status}</p></div>
      {active ? <strong>已开启</strong>
        : !unavailable ? <button type="button" disabled={busy !== "" || capabilities.isPending} onClick={() => void enable()}>{busy === "enable" ? "正在开启…" : "开启通知"}</button> : null}
    </header>
    {active && serverSubscription ? <div className="oc-m6-notification-controls">
      <label>最低级别<select value={serverSubscription.minimum_severity} disabled={busy !== ""} onChange={(event) => void update({ minimum_severity: event.target.value as "high" | "critical" })}><option value="high">重要及以上</option><option value="critical">仅紧急</option></select></label>
      <label>静默开始<input type="time" value={serverSubscription.quiet_start} disabled={busy !== ""} onChange={(event) => void update({ quiet_start: event.target.value })} /></label>
      <label>静默结束<input type="time" value={serverSubscription.quiet_end} disabled={busy !== ""} onChange={(event) => void update({ quiet_end: event.target.value })} /></label>
      <button type="button" disabled={busy !== ""} onClick={() => void test()}>{busy === "test" ? "发送中…" : "发送测试通知"}</button>
      <button type="button" disabled={busy !== ""} onClick={() => void disable()}>{busy === "disable" ? "关闭中…" : "关闭此设备通知"}</button>
    </div> : null}
    {message ? <p className="oc-m6-notification-result" role="status">{message}</p> : null}
    {active ? <small>通知正文不显示任务详情，点击后进入 OC 查看。紧急或阻塞事项不受静默时段限制。</small> : null}
  </section>;
}
