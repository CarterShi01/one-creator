import { readAppearance, THEMES, writeAppearance } from "../../design/appearance";
import { useEffect, useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import type { PlatformBridge } from "../../platform/contract";
import { observeConnectionState, updateConnectionState } from "../../query/connection-state";
import { commandMetadata, commandsChanged, executeCommand, installCommandShortcuts, observeCommands, registerCommands, type WorkspaceCommand } from "../commands";
import { openDiagnostics } from "../chrome/DiagnosticsPanel";
import type { NavigationBranch, NavigationNode } from "../navigation/navigation.model";
import { currentWorkspaceHref, navigateWorkspace } from "./workspace-route";
import { currentOperationId } from "../../platform/diagnostics";
import { createAppSessionStore } from "../../state/app-session/app-session.store";
import { openDesktopSettings } from "../chrome/DesktopSettings";

const session = createAppSessionStore();
let paletteFocus: HTMLElement | null = null;
let paletteRestoreFocus = true;
let stopCurrent: (() => void) | null = null;
export function commandPaletteOpen(): boolean { return session.getState().commandPaletteOpen; }
export function useCommandPaletteOpen(): boolean { return useSyncExternalStore(observeCommands, commandPaletteOpen); }
export function closeCommandPalette(restoreFocus = true): void {
  if (commandPaletteOpen()) paletteRestoreFocus = restoreFocus;
  session.getState().setCommandPaletteOpen(false);
  commandsChanged();
}
export function restoreCommandPaletteFocus(): void {
  if (paletteRestoreFocus && paletteFocus?.isConnected) paletteFocus.focus({ preventScroll: true });
}

export function workspaceDestinations(branches: readonly NavigationBranch[]) {
  const destinations = new Map<string, { id: string; label: string; href: string }>();
  const visit = (nodes: readonly NavigationNode[], ancestors: readonly string[]) => {
    for (const node of nodes) {
      const path = [...ancestors, node.label];
      destinations.set(node.href, { id: node.id, label: path.join(" / "), href: node.href });
      visit(node.children ?? [], path);
    }
  };
  visit(branches, []);
  return [...destinations.values()];
}

export function initializeCommands(client: QueryClient, bridge: PlatformBridge): () => void {
  stopCurrent?.();
  const host = (id: string) => bridge.commands?.invokeHost(id, currentOperationId());
  const values: WorkspaceCommand[] = [
    { id: "app.connection", label: "连接与运行状态", group: "application", available: () => bridge.capabilities.connectionSettings, run: () => bridge.openConnection() },
    { id: "app.account", label: "账户与设置", group: "application", run: () => bridge.openAccount() },
    { id: "app.quit", label: "退出…", group: "application", shortcut: "Mod+Q", available: () => bridge.commands !== null, run: () => host("app.quit") },
    { id: "app.palette", label: "前往", group: "view", shortcut: "Mod+K", available: () => window.location.pathname === "/cockpit", run: () => {
      if (commandPaletteOpen()) closeCommandPalette();
      else { paletteRestoreFocus = true; paletteFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null; session.getState().setCommandPaletteOpen(true); commandsChanged(); }
    } },
    { id: "app.back", label: "后退", group: "view", shortcut: "Alt+ArrowLeft", run: () => { window.dispatchEvent(new Event("cockpit-before-navigate")); window.history.back(); } },
    { id: "app.forward", label: "前进", group: "view", shortcut: "Alt+ArrowRight", run: () => { window.dispatchEvent(new Event("cockpit-before-navigate")); window.history.forward(); } },
    { id: "app.refresh", label: "刷新", group: "view", shortcut: "Mod+R", run: () => client.invalidateQueries() },
    { id: "app.new-window", label: "在新窗口打开", group: "window", shortcut: "Mod+Shift+N", available: () => bridge.capabilities.windows && window.location.pathname === "/cockpit", run: () => bridge.openWindow(currentWorkspaceHref()) },
    { id: "app.diagnostics", label: "设置 · 诊断", group: "help", shortcut: "Mod+Shift+L", available: () => bridge.diagnostics !== null, run: openDiagnostics },
    { id: "app.desktop-settings", label: "桌面设置", group: "application", available: () => bridge.desktop !== null, run: openDesktopSettings },
    { id: "app.check-updates", label: "检查更新…", group: "help", available: () => bridge.capabilities.updates,
      run: () => bridge.openConnection({ updates: true }) },
    // 色调 (系统 › 设置 › 外观), also in the View menu.
    ...THEMES.map((theme) => ({
      id: `appearance.theme.${theme.id}`, label: `色调：${theme.label}`, group: "view" as const,
      run: () => writeAppearance({ ...readAppearance(), followSystem: false, theme: theme.id }),
    })),
    { id: "appearance.follow-system", label: "色调：跟随系统明暗", group: "view", run: () => writeAppearance({ ...readAppearance(), followSystem: true }) },
    { id: "app.export-logs", label: "导出诊断日志", group: "help", available: () => bridge.diagnostics !== null, run: () => host("app.export-logs") },
    ...(["undo", "redo", "cut", "copy", "paste", "select-all"] as const).map((id, index) => ({
      id: `edit.${id}`, label: ["撤销", "重做", "剪切", "复制", "粘贴", "全选"][index]!, group: "edit" as const,
      shortcut: ["Mod+Z", "Mod+Shift+Z", "Mod+X", "Mod+C", "Mod+V", "Mod+A"][index]!,
      available: () => bridge.commands !== null, run: () => host(`edit.${id}`),
    })),
  ];
  const stop = registerCommands("application", values);
  const keys = installCommandShortcuts(window);
  const state = observeConnectionState(commandsChanged);
  const invoke = bridge.commands?.observe((id) => { void executeCommand(id, "menu"); });
  let queued = false;
  const publish = () => {
    if (!bridge.commands || queued) return;
    queued = true;
    queueMicrotask(() => {
      queued = false;
      void bridge.commands!.publish(commandMetadata()).catch(() => {
        updateConnectionState({ actionError: "应用菜单暂时无法更新，请在命令面板中操作。" });
      });
    });
  };
  const menu = observeCommands(publish);
  const route = () => closeCommandPalette(false);
  window.addEventListener("cockpit-route-change", route);
  window.addEventListener("popstate", route);
  publish();
  const cleanup = () => {
    window.removeEventListener("cockpit-route-change", route);
    window.removeEventListener("popstate", route);
    menu(); invoke?.(); state(); keys(); stop(); closeCommandPalette();
  };
  stopCurrent = cleanup;
  return cleanup;
}

export function useNavigationCommands(branches: readonly NavigationBranch[]): void {
  useEffect(() => registerCommands("navigation", workspaceDestinations(branches).map((destination) => ({
    id: `navigate.${destination.id}`, label: destination.label, group: "navigation",
    run: () => navigateWorkspace(destination.href, true),
  }))), [branches]);
}
