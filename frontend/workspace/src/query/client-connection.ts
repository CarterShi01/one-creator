import { onlineManager } from "@tanstack/react-query";
import type { NetworkState, PlatformBridge } from "../platform/contract";
import { updateConnectionState } from "./connection-state";

let stopCurrent: (() => void) | null = null;
export function initializeClientConnection(bridge: PlatformBridge, target: Window = window): () => void {
  stopCurrent?.();
  let active = true;
  const network = (state: NetworkState) => {
    if (!active) return;
    target.document.documentElement.dataset.ocNetwork = state.connected ? state.type : "none";
    // Windows' system reachability signal can flap while this OC remains
    // reachable. Keep reads runnable so navigation and retry can prove the
    // connection; ApiClient records the actual request outcome and mutations
    // still fail closed while that outcome is offline.
    onlineManager.setOnline(true);
    updateConnectionState({ network: state.connected ? "unknown" : "offline" });
    if (state.connected) target.dispatchEvent(new Event("cockpit-platform-resume"));
  };
  const stopNetwork = bridge.observeNetwork(network);
  const stopLifecycle = bridge.observeLifecycle((state) => {
    target.document.documentElement.dataset.ocLifecycle = state;
    if (state === "foreground") target.dispatchEvent(new Event("cockpit-platform-resume"));
  });
  void bridge.getNetworkState().then(network, () => {
    if (active) updateConnectionState({ actionError: "暂时无法确认网络状态，请检查连接后重试。" });
  });
  const stop = () => { active = false; stopNetwork(); stopLifecycle(); };
  stopCurrent = stop;
  return stop;
}
