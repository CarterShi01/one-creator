import { requestEpoch } from "./request-context";
import { isResourceChange, type ResourceChangeBridge, type ResourceNotice, type ResourceStreamState } from "./resource-changes";
import { recordDiagnostic } from "./diagnostics";

export function createBrowserResourceChanges(target: Window): ResourceChangeBridge | null {
  const Source = (target as Window & { EventSource?: typeof EventSource }).EventSource;
  if (!Source) return null;
  const listeners = new Set<(notice: ResourceNotice) => void>();
  let source: EventSource | null = null;
  let timer: number | null = null;
  let attempt = 0;
  let state: ResourceNotice = { type: "state", state: "idle", epoch: requestEpoch() };
  const emit = (notice: ResourceNotice) => {
    if (notice.type === "state") state = notice;
    for (const listener of listeners) listener(notice);
  };
  const status = (value: ResourceStreamState, epoch = requestEpoch()) => emit({ type: "state", state: value, epoch });
  const close = () => {
    if (timer !== null) target.clearTimeout(timer);
    timer = null;
    source?.close();
    source = null;
  };
  const connect = () => {
    close();
    if (!listeners.size) return;
    const epoch = requestEpoch();
    if (!listeners.size) return;
    let sequence = 0;
    let ready = false;
    status("connecting", epoch);
    const active = new Source("/v1/changes", { withCredentials: true });
    source = active;
    const current = () => {
      if (source !== active) return false;
      if (epoch === requestEpoch()) return true;
      close();
      status("idle");
      return false;
    };
    const retry = () => {
      if (!current()) return;
      close();
      status("degraded", epoch);
      timer = target.setTimeout(connect, Math.min(30_000, 1000 * 2 ** Math.min(attempt++, 5)) * (.8 + Math.random() * .4));
    };
    const listen = (name: string, callback: (value: unknown, event: MessageEvent<string>) => void) => {
      active.addEventListener(name, (event: MessageEvent<string>) => {
        if (!current()) return;
        try {
          if (typeof event.data !== "string" || event.data.length > 8192) throw new TypeError("Invalid change event");
          callback(JSON.parse(event.data), event);
        } catch {
          recordDiagnostic("error", { event: "push-invalid", error: "TypeError" }, null);
          retry();
        }
      });
    };
    listen("ready", (value) => {
      if (!value || typeof value !== "object" || !("sequence" in value) || value.sequence !== 0 || Object.keys(value).length !== 1 || ready) {
        throw new TypeError("Invalid ready");
      }
      ready = true;
      attempt = 0;
      status("live", epoch);
      emit({ type: "reset", epoch });
    });
    listen("change", (value, event) => {
      if (!ready || !isResourceChange(value) || value.sequence !== sequence + 1 || event.lastEventId !== String(value.sequence)) {
        throw new TypeError("Invalid change sequence");
      }
      sequence = value.sequence;
      recordDiagnostic("push", { event: "resource-changed", resource: value.resource }, null);
      emit({ type: "change", change: value, epoch });
    });
    listen("reset", (value) => {
      if (!value || typeof value !== "object" || !("reason" in value) || Object.keys(value).length !== 1
        || !["overflow", "source_unavailable", "authorization_changed"].includes(String(value.reason))) throw new TypeError("Invalid reset");
      if (value.reason === "authorization_changed") emit({ type: "identity", epoch });
      retry();
    });
    active.addEventListener("error", retry);
  };
  return {
    owner: "page",
    state: async () => state,
    observe(listener) {
      listeners.add(listener);
      if (listeners.size === 1) connect();
      else listener(state);
      return () => {
        listeners.delete(listener);
        if (!listeners.size) { close(); state = { type: "state", state: "idle", epoch: requestEpoch() }; }
      };
    },
  };
}
