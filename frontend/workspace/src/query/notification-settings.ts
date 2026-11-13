import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { notificationsApi, type NotificationSubscriptionSummary } from "./notifications.api";
import { probeQueries } from "./probe.queries";
import { currentCacheIdentity } from "./persistence";
import { useOperationMutation } from "./operation-mutation";
import { persistenceKey } from "../state/persistence/namespace";
import { recordDiagnostic } from "../platform/diagnostics";

function applicationKey(value: string): Uint8Array<ArrayBuffer> {
  const raw = atob(value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - value.length % 4) % 4));
  return Uint8Array.from(raw, (character) => character.charCodeAt(0));
}
function sameApplicationKey(subscription: PushSubscription, key: Uint8Array): boolean {
  const current = subscription.options.applicationServerKey;
  return !!current && current.byteLength === key.length && new Uint8Array(current).every((value, index) => value === key[index]);
}
function readDevice(key: string): string {
  try { return localStorage.getItem(key) ?? ""; }
  catch { recordDiagnostic("error", { event: "cache-error", error: "Error" }, null); return ""; }
}

export function useBrowserNotificationSettings(targetPath: "/" | "/m") {
  const client = useQueryClient(), principal = useQuery(probeQueries.principal());
  const identity = principal.data?.principal?.id ?? principal.data?.user ?? "anonymous";
  const key = persistenceKey("push", `${currentCacheIdentity()?.server ?? window.location.origin}:${identity}`, "device", 1);
  const capabilities = useQuery({ queryKey: ["notifications", "capabilities"], queryFn: ({ signal }) => notificationsApi.capabilities(signal), staleTime: 60_000 });
  const subscriptions = useQuery({ queryKey: ["notifications", "subscriptions"], queryFn: ({ signal }) => notificationsApi.subscriptions(signal), staleTime: 10_000 });
  const [deviceId, setDeviceId] = useState(() => readDevice(key)), [browserSubscription, setBrowserSubscription] = useState<PushSubscription | null>(null);
  const [message, setMessage] = useState("");
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && typeof Notification.requestPermission === "function";
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
  const standalone = window.matchMedia("(display-mode: standalone)").matches || Boolean((navigator as Navigator & { standalone?: boolean }).standalone);
  const needsHomeScreenInstall = ios && !standalone;
  const serverSubscription = useMemo(() => subscriptions.data?.subscriptions.find((row) => row.subscription_id === deviceId), [deviceId, subscriptions.data]);
  const active = Boolean(browserSubscription && serverSubscription?.enabled);
  useEffect(() => { setDeviceId(readDevice(key)); setMessage(""); }, [key]);
  useEffect(() => {
    if (!supported) return;
    let active = true;
    void navigator.serviceWorker.getRegistration().then((registration) => registration?.pushManager.getSubscription() ?? null)
      .then((value) => { if (active) setBrowserSubscription(value); }, () => { if (active) setMessage("无法读取这台设备的通知状态，请稍后重试。"); });
    return () => { active = false; };
  }, [supported, key]);
  const refresh = () => client.invalidateQueries({ queryKey: ["notifications", "subscriptions"] });
  const failure = (error: unknown) => setMessage(error instanceof Error ? error.message : "通知操作没有完成，请重试。");
  const enableMutation = useOperationMutation({
    mutationFn: async (_input: void, operation) => {
      if (!supported || !capabilities.data?.configured || !capabilities.data.public_key) throw new Error("当前设备或 OC 尚未配置通知。");
      const expected = applicationKey(capabilities.data.public_key);
      const permission = Notification.permission === "default" ? await Notification.requestPermission() : Notification.permission;
      if (permission !== "granted") throw new Error("通知权限没有开启，请到系统设置中允许 OC 发送通知。");
      const registration = await navigator.serviceWorker.getRegistration();
      if (!registration?.active) throw new Error("通知组件仍在准备，请稍后重试。");
      let existing = await registration.pushManager.getSubscription();
      if (existing && (!sameApplicationKey(existing, expected) || !serverSubscription)) {
        await existing.unsubscribe(); existing = null;
      }
      const selected = existing ?? await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: expected });
      const result = await operation.run(() => notificationsApi.subscribe(selected.toJSON(), Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC", targetPath));
      let warning = "";
      if (deviceId && deviceId !== result.subscription.subscription_id) {
        try { await operation.run(() => notificationsApi.remove(deviceId)); }
        catch { warning = "新通知已开启，但旧订阅未能清理，请检查通知设置。"; }
      }
      return { result, selected, warning };
    },
    onSuccess: async ({ result, selected, warning }) => {
      setDeviceId(result.subscription.subscription_id); setBrowserSubscription(selected);
      try { localStorage.setItem(key, result.subscription.subscription_id); }
      catch { setMessage("通知已开启，但本机标记无法保存，请检查浏览器存储权限。"); await refresh(); return; }
      await refresh(); setMessage(warning || "这台设备已连接关键事项通知。");
    },
    onError: failure,
  });
  const disableMutation = useOperationMutation({
    mutationFn: async (_input: void, operation) => {
      if (!serverSubscription) throw new Error("没有找到当前设备的通知订阅，请刷新。");
      await operation.run(() => notificationsApi.remove(serverSubscription.subscription_id));
      await browserSubscription?.unsubscribe();
    },
    onSuccess: async () => {
      setDeviceId(""); setBrowserSubscription(null);
      try { localStorage.removeItem(key); }
      catch { setMessage("服务端通知已关闭，但本机标记未能清除，请检查浏览器存储权限。"); await refresh(); return; }
      await refresh(); setMessage("这台设备的通知已关闭。");
    },
    onError: failure,
  });
  const updateMutation = useOperationMutation({
    mutationFn: (changes: Partial<NotificationSubscriptionSummary>) => {
      if (!serverSubscription) throw new Error("没有找到当前设备的通知订阅，请刷新。");
      return notificationsApi.update(serverSubscription.subscription_id, changes);
    },
    onSuccess: async () => { await refresh(); setMessage("通知偏好已保存。"); }, onError: failure,
  });
  const testMutation = useOperationMutation({
    mutationFn: () => {
      if (!serverSubscription) throw new Error("没有找到当前设备的通知订阅，请刷新。");
      return notificationsApi.test(serverSubscription.subscription_id);
    },
    onSuccess: (result) => setMessage(result.delivered ? "测试通知已发出，请查看通知中心。" : "推送服务没有确认送达，请稍后重试。"), onError: failure,
  });
  const busy = enableMutation.isPending ? "enable" : disableMutation.isPending ? "disable" : updateMutation.isPending ? "save" : testMutation.isPending ? "test" : "";
  const unavailable = !supported ? "这个浏览器不支持系统通知。"
    : needsHomeScreenInstall ? "在 iPhone Safari 中点“分享 → 添加到主屏幕”，再从主屏幕打开，就能开启通知。"
      : capabilities.isError && !capabilities.data ? "暂时无法确认这个 OC 的通知功能，稍后再试。"
        : capabilities.data && !capabilities.data.configured ? "这个 OC 还没有启用手机通知，需要管理员在服务器上配置后才能使用。" : "";
  return { capabilities, subscriptions, serverSubscription, active, busy, unavailable, message,
    status: active ? "这台设备会收到阻塞、紧急和重要事项的提醒。" : unavailable || "离开 OC 后，仍能收到需要你处理的关键事项。",
    enable: () => enableMutation.mutate(), disable: () => disableMutation.mutate(),
    update: (changes: Partial<NotificationSubscriptionSummary>) => updateMutation.mutate(changes), test: () => testMutation.mutate() };
}
