/**
 * Where a resource's first screen was left (resource-experience spec 4.3).
 *
 * The memory itself lives in the workspace UI store, whose namespace already
 * separates OC addresses and accounts. This module only knows when a module is
 * entered afresh: then its first screen starts from a new order instead of the
 * remembered one. Moving between a module's collection and its details keeps
 * the memory; arriving from another module (or after a reload) does not.
 */
import { useCallback } from "react";
import { useWorkspaceUiApi } from "@/state/workspace-ui/WorkspaceUiProvider";
import type { CollectionMemory } from "@/state/workspace-ui/workspace-ui.store";

let lastModule = "";

/** Record that `module`'s page mounted; true when it was entered from somewhere else. */
export function noteVisit(module: string): boolean {
  const fresh = lastModule !== module;
  lastModule = module;
  return fresh;
}

/** Read and write one collection's memory; inert outside the workspace UI provider. */
export function useCollectionMemory(key: string): {
  readonly read: () => CollectionMemory | undefined;
  readonly write: (patch: CollectionMemory) => void;
  readonly forget: () => void;
} {
  const api = useWorkspaceUiApi();
  const read = useCallback(() => api?.getState().collections[key], [api, key]);
  const write = useCallback((patch: CollectionMemory) => api?.getState().rememberCollection(key, patch), [api, key]);
  const forget = useCallback(() => api?.getState().forgetCollections(key), [api, key]);
  return { read, write, forget };
}

/** The scrolling element that holds a collection: the page's middle column. */
export function scrollerOf(element: Element | null): HTMLElement | null {
  return element?.closest<HTMLElement>(".oc-resource-page__collection") ?? null;
}
