"use strict";

function createDesktopNotifications({ Notification, getScope, readMessage, isForeground, enabled, open, onError, log }) {
  const seen = new Set(), pending = new Set(), displayed = new Set();
  let disposed = false;
  const current = (scope) => {
    const next = getScope();
    return !disposed && next && scope && next.epoch === scope.epoch && next.server === scope.server
      && next.account === scope.account && next.revision === scope.revision;
  };
  const supported = () => Notification.isSupported();
  return {
    supported,
    change(notice) {
      if (disposed || notice.type !== "change" || notice.change.resource !== "message" || !enabled() || !supported() || isForeground()) return;
      const scope = getScope(), id = notice.change.id;
      if (!scope || scope.epoch !== notice.epoch) return;
      if (typeof id !== "string" || !/^msg_[a-f0-9]{24}$/.test(id)) {
        log("error", { event: "native-notification", error: "TypeError" });
        return;
      }
      const key = `${scope.epoch}:${id}`;
      if (pending.has(key) || seen.has(key)) return;
      pending.add(key);
      void (async () => {
        const view = await readMessage(id, scope);
        if (!current(scope) || !enabled() || isForeground()) return;
        if (!view?.message || view.message.message_id !== id) throw new TypeError("Invalid notification message receipt");
        if (view.message.kind !== "action_required" || view.message.state !== "open" || view.effective_disposition !== "unread") return;
        const notification = new Notification({ title: "OC · 有消息需要你处理", body: "打开 OC 查看并回应。", silent: false });
        notification.on("click", () => {
          void Promise.resolve().then(() => {
            if (current(scope) && enabled()) {
              // 自动化 › 消息, with every filter off so the message is shown whoever it waits for.
              return open(`/cockpit?${new URLSearchParams({ v: "automation", automation_view: "messages", f: "all", msg: id })}`, scope);
            }
          }).catch(() => {
            if (!current(scope)) return;
            onError("消息窗口未能打开，请从 OC 中查看。");
            log("error", { event: "native-notification", error: "Error" });
          });
        });
        notification.on("failed", () => {
          seen.delete(key);
          if (!current(scope)) return;
          onError("系统通知未能显示，请检查系统的通知设置。");
          log("error", { event: "native-notification", error: "Error" });
        });
        notification.on("close", () => displayed.delete(notification));
        displayed.add(notification);
        seen.add(key);
        if (seen.size > 2000) seen.delete(seen.values().next().value);
        notification.show();
        log("host", { event: "native-notification", state: "connected" });
      })().catch(() => {
        seen.delete(key);
        if (!current(scope)) return;
        onError("系统通知暂时无法读取消息，请在 OC 中查看。");
        log("error", { event: "native-notification", error: "Error" });
      }).finally(() => pending.delete(key));
    },
    reset() { seen.clear(); for (const notification of displayed) notification.close(); displayed.clear(); },
    close() { disposed = true; this.reset(); },
  };
}
module.exports = { createDesktopNotifications };
