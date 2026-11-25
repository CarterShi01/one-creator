/**
 * Direct actions: the page carries them out itself.
 *
 * The catalog names an operation by `command` (e.g. `project.archive`); this
 * table maps a command to the handler that runs it. A handler reuses the
 * existing form, confirmation and mutation of that operation; it never adds a
 * second way to do the same thing. The ribbon shows a direct action only when
 * its command has a handler here, so an unknown command is simply absent.
 *
 * Each resource registers its own handlers while its page is open (S6); the
 * generic ones below (navigate, confirm-and-call) cover the simple cases.
 */
import type { ReactNode } from "react";
import type { ActionTarget, ResourceModule } from "@/query";

export interface ConfirmRequest {
  readonly title: string;
  readonly body: string;
  readonly confirmLabel?: string;
  readonly danger?: boolean;
}

/** What a handler may use: the selection and the page's own dialogs. */
export interface DirectActionContext {
  readonly module: ResourceModule;
  readonly target?: ActionTarget | undefined;
  navigate(href: string): void;
  /** The page's confirmation dialog; resolves false when the person cancels. */
  confirm(request: ConfirmRequest): Promise<boolean>;
  /** Open a form in the page's dialog; the form calls `close` when it is done. */
  open(title: string, render: (close: () => void) => ReactNode): void;
  /** One plain sentence under the ribbon (e.g. 「已归档」). */
  notify(text: string, failed?: boolean): void;
}

export type DirectActionHandler = (context: DirectActionContext) => void | Promise<unknown>;

const handlers = new Map<string, { readonly owner: string; readonly handler: DirectActionHandler }>();
const listeners = new Set<() => void>();
let version = 0;

function changed(): void {
  version++;
  for (const listener of listeners) listener();
}

export function observeDirectActions(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
export function directActionsVersion(): number { return version; }

/**
 * Register handlers for some commands. A command has one owner at a time; a
 * later registration of the same command replaces it until it is disposed.
 */
export function registerDirectActions(owner: string, table: Readonly<Record<string, DirectActionHandler>>): () => void {
  const previous = new Map<string, { readonly owner: string; readonly handler: DirectActionHandler }>();
  for (const [command, handler] of Object.entries(table)) {
    if (!/^[a-z][a-z0-9-]*\.[a-z][a-z0-9-]*$/.test(command)) throw new TypeError(`invalid command ${command}`);
    const current = handlers.get(command);
    if (current) previous.set(command, current);
    handlers.set(command, { owner, handler });
  }
  changed();
  return () => {
    for (const command of Object.keys(table)) {
      if (handlers.get(command)?.owner !== owner) continue;
      const before = previous.get(command);
      if (before) handlers.set(command, before); else handlers.delete(command);
    }
    changed();
  };
}

export function knowsCommand(command: string): boolean {
  return handlers.has(command);
}

export function directActionHandler(command: string): DirectActionHandler | undefined {
  return handlers.get(command)?.handler;
}

/** Run the handler for `command`; false when none is registered. */
export async function runDirectAction(command: string, context: DirectActionContext): Promise<boolean> {
  const handler = directActionHandler(command);
  if (!handler) return false;
  await handler(context);
  return true;
}

// ---- generic handlers --------------------------------------------------------

/** Go to a page computed from the selection; nothing when it yields no address. */
export function navigateHandler(href: (target: ActionTarget | undefined) => string | null): DirectActionHandler {
  return (context) => {
    const destination = href(context.target);
    if (destination) context.navigate(destination);
  };
}

/**
 * Ask once, then call one existing route. `done` is the sentence shown after
 * success; a failure shows the server's message.
 */
export function confirmAndCall(options: {
  readonly confirm: (target: ActionTarget | undefined) => ConfirmRequest;
  readonly call: (target: ActionTarget | undefined) => Promise<unknown>;
  readonly done: string;
}): DirectActionHandler {
  return async (context) => {
    if (!await context.confirm(options.confirm(context.target))) return;
    try {
      await options.call(context.target);
      context.notify(options.done);
    } catch (error) {
      context.notify(error instanceof Error && error.message ? error.message : "没有完成，请稍后重试。", true);
    }
  };
}

/** `project.history`: the project's folder in 主机 › 文件, where its history and restore live. */
export function projectHistoryHref(target: ActionTarget | undefined): string | null {
  return target?.kind === "project" ? `/cockpit?v=system&system=files&path=projects/${encodeURIComponent(target.id)}` : null;
}

/**
 * Handlers that need nothing resource-specific. Registered once by the
 * template; S6 adds the rest per resource (see LOG.md S5 for the list).
 */
export const BUILTIN_DIRECT_ACTIONS: Readonly<Record<string, DirectActionHandler>> = {
  "project.history": navigateHandler(projectHistoryHref),
};
