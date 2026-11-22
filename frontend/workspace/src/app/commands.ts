import { useMemo, useSyncExternalStore } from "react";
import type { CommandGroup, CommandMetadata } from "../platform/commands";
import { beginOperation, recordDiagnostic, withOperation } from "../platform/diagnostics";
import { updateConnectionState } from "../query/connection-state";

export interface WorkspaceCommand {
  readonly id: string;
  readonly label: string;
  readonly group: CommandGroup;
  readonly shortcut?: string;
  /**
   * What the command palette shows beside the label (e.g. 「复制给 Agent」).
   * Palette-only: it is not part of the metadata published to the host menu.
   */
  readonly detail?: string;
  readonly available?: () => boolean;
  run(): void | Promise<unknown>;
}

const commands = new Map<string, { readonly owner: string; readonly command: WorkspaceCommand }>();
const listeners = new Set<() => void>();
let version = 0;

export function commandsChanged(): void {
  version++;
  for (const listener of listeners) listener();
}

export function observeCommands(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function registerCommands(owner: string, values: readonly WorkspaceCommand[]): () => void {
  const ids = new Set<string>();
  for (const command of values) {
    if (!/^[a-z][a-z0-9._/-]{0,127}$/.test(command.id) || !command.label || command.label.length > 120
      || /[\u0000-\u001f\u007f]/u.test(command.label) || ids.has(command.id) || commands.has(command.id)) {
      throw new TypeError("命令标识重复或定义无效。");
    }
    ids.add(command.id);
  }
  for (const command of values) commands.set(command.id, { owner, command });
  commandsChanged();
  return () => {
    for (const id of ids) if (commands.get(id)?.owner === owner) commands.delete(id);
    commandsChanged();
  };
}

export function commandMetadata(): readonly CommandMetadata[] {
  return [...commands.values()].map(({ command }) => ({
    id: command.id, label: command.label, group: command.group,
    ...(command.shortcut ? { shortcut: command.shortcut } : {}),
    enabled: command.available?.() ?? true,
  }));
}

/** The palette-only description of a registered command, if it has one. */
export function commandDetail(id: string): string | undefined {
  return commands.get(id)?.command.detail;
}

export function useCommands(): readonly CommandMetadata[] {
  const snapshot = useSyncExternalStore(observeCommands, () => version);
  return useMemo(commandMetadata, [snapshot]);
}

export async function executeCommand(id: string, control = "keyboard"): Promise<boolean> {
  const command = commands.get(id)?.command;
  if (!command || command.available?.() === false) {
    updateConnectionState({ actionError: "这个命令当前不可用。" });
    return false;
  }
  const operation = beginOperation({ event: "command", control, name: command.label });
  try {
    await withOperation(operation, () => command.run());
    return true;
  } catch (error) {
    recordDiagnostic("error", { event: "command-failed", error: error instanceof Error ? error.name : "Error" }, operation);
    updateConnectionState({ actionError: "命令未能完成，请检查当前连接或内容后重试。" });
    return false;
  }
}

export function shortcutMatches(shortcut: string, event: KeyboardEvent): boolean {
  const parts = shortcut.toLowerCase().split("+"), key = parts.pop();
  const mod = parts.includes("mod");
  return event.key.toLowerCase() === key && (event.ctrlKey || event.metaKey) === mod
    && event.altKey === parts.includes("alt") && event.shiftKey === parts.includes("shift");
}

export function installCommandShortcuts(target: Window): () => void {
  const keydown = (event: KeyboardEvent) => {
    if (event.defaultPrevented || event.isComposing || event.repeat) return;
    const command = commandMetadata().find((command) => command.enabled && command.shortcut
      && !command.id.startsWith("edit.") && shortcutMatches(command.shortcut, event));
    if (!command) return;
    event.preventDefault();
    void executeCommand(command.id);
  };
  target.addEventListener("keydown", keydown);
  return () => target.removeEventListener("keydown", keydown);
}
