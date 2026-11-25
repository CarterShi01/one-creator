import type { ConnectionBridge, HostConnection } from "@/platform/connection";
import { operationHost, type AuthState, type ConnectionState, type NativeHost, type RuntimeResult, type ServerCompatibility } from "../native";
import { navigateClient } from "../router";
import { forgetOnboarded, onboardingPhases, redactedState } from "./phases";

function stateOf(result: RuntimeResult | ConnectionState | null | undefined): ConnectionState | null {
  if (!result) return null;
  const candidate = (result as RuntimeResult).state ?? result;
  return candidate && typeof candidate === "object" && "phase" in candidate ? candidate as ConnectionState : null;
}

/**
 * 连接 for the workspace: the native connection read as one state, and the few
 * actions that belong to the connection itself. Everything goes through the
 * native host; nothing here holds a credential.
 */
export function createConnectionBridge(host: NativeHost, target: Window = window): ConnectionBridge {
  let state: ConnectionState | null = null;
  let auth: AuthState | null = null;
  let compatibility: ServerCompatibility | null = null;
  let last: RuntimeResult | null = null;
  let checkedAt = new Date().toISOString();
  const listeners = new Set<(connection: HostConnection) => void>();

  const compose = (): HostConnection => ({
    placement: state?.mode === "create" ? "local" : state?.mode === "join" ? "remote" : null,
    endpoint: typeof state?.endpoint === "string" ? state.endpoint : null,
    phase: typeof state?.phase === "string" ? state.phase : "unknown",
    authorization: auth?.phase ?? "unknown",
    account: auth?.account ?? null,
    compatible: compatibility ? compatibility.compatible : null,
    incompatibility: compatibility && !compatibility.compatible ? compatibility.reason ?? "unknown" : null,
    hostVersion: compatibility?.productVersion ?? null,
    checkedAt,
  });
  const emit = () => { const value = compose(); for (const listener of listeners) listener(value); return value; };

  const refresh = async (connection = operationHost(host), withStatus = true): Promise<HostConnection> => {
    const [result, authState, compatible] = await Promise.all([
      withStatus ? connection.server.invoke("status").catch(() => null) : Promise.resolve(null),
      connection.auth.status().catch(() => null),
      connection.server.compatibility().catch(() => null),
    ]);
    if (result) { last = result; state = stateOf(result) ?? state; }
    if (authState) auth = authState;
    compatibility = compatible;
    checkedAt = new Date().toISOString();
    return emit();
  };

  let subscribed = false;
  const subscribe = () => {
    if (subscribed) return;
    subscribed = true;
    host.server.onState((next) => { state = next; checkedAt = new Date().toISOString(); emit(); void refresh(operationHost(host), false); });
    host.auth.onChange((next) => { auth = next; emit(); });
  };

  const run = async (action: string, input?: Record<string, unknown>): Promise<HostConnection> => {
    const connection = operationHost(host);
    const result = await connection.server.invoke(action, input);
    last = result;
    state = stateOf(result) ?? state;
    return refresh(connection, false);
  };

  return {
    read: () => { subscribe(); return refresh(); },
    observe: (listener) => { subscribe(); listeners.add(listener); return () => { listeners.delete(listener); }; },
    reauthorize: async () => {
      const connection = operationHost(host);
      auth = await connection.auth.signIn();
      return refresh(connection, false);
    },
    signOut: async () => {
      const connection = operationHost(host);
      auth = await connection.auth.signOut();
      return refresh(connection, false);
    },
    disconnect: async () => {
      await operationHost(host).server.invoke("disconnect-view", { confirmed: true });
      forgetOnboarded();
      navigateClient("/connect", target);
    },
    start: () => run("start"),
    stop: () => run("stop"),
    prepareUninstall: async () => {
      const result = await operationHost(host).server.invoke("prepare-uninstall", { confirmed: true });
      const safe = result?.safeToUninstall === true;
      if (safe) forgetOnboarded();
      return {
        safe,
        message: !safe ? "还不能安全卸载，请看上面的提示。"
          : host.platform === "darwin"
            ? "已准备好卸载，数据已保留。现在可以退出 OC 应用，并把「应用程序」里的 OC 移到废纸篓。"
            : "已准备好卸载，数据已保留。现在可以退出 OC 应用，并在系统设置中移除它。",
      };
    },
    supportText: async () => {
      const current = await refresh();
      return JSON.stringify({
        phases: onboardingPhases({ state, auth, compatibility, connectedAgents: null }),
        placement: current.placement,
        endpoint: current.endpoint,
        phase: current.phase,
        authorization: current.authorization,
        compatible: current.compatible,
        incompatibility: current.incompatibility,
        hostVersion: current.hostVersion,
        checkedAt: current.checkedAt,
        ...(last ? { last: redactedState(last) } : {}),
      }, null, 2);
    },
  };
}
