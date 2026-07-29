export const UI_ACTION_IDS = ["ui.navigate", "ui.select-object", "ui.apply-filter", "ui.reveal-evidence"] as const;
export type UiActionId = (typeof UI_ACTION_IDS)[number];

export type UiActionCall =
  | { id: "ui.navigate"; params: { view: string } }
  | { id: "ui.select-object"; params: { object_ref: string } }
  | { id: "ui.apply-filter"; params: { view: string; key: string; value: string } }
  | { id: "ui.reveal-evidence"; params: { href: string; label: string } };

function object(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : null;
}

export function parseUiActionCall(value: unknown): UiActionCall | null {
  const call = object(value);
  const params = object(call?.params);
  if (!call || !params) return null;
  if (call.id === "ui.navigate" && typeof params.view === "string") {
    return { id: call.id, params: { view: params.view } };
  }
  if (call.id === "ui.select-object" && typeof params.object_ref === "string") {
    return { id: call.id, params: { object_ref: params.object_ref } };
  }
  if (call.id === "ui.apply-filter"
      && typeof params.view === "string"
      && typeof params.key === "string"
      && typeof params.value === "string") {
    return { id: call.id, params: { view: params.view, key: params.key, value: params.value } };
  }
  if (call.id === "ui.reveal-evidence"
      && typeof params.href === "string"
      && typeof params.label === "string") {
    return { id: call.id, params: { href: params.href, label: params.label } };
  }
  return null;
}

export interface UiActionProposal {
  id: string;
  label: string;
  description: string;
  call: UiActionCall;
}

export type UiActionResult =
  | { state: "succeeded"; action_id: UiActionId; observation: string }
  | { state: "failed"; action_id: UiActionId | "unknown"; observation: string };
