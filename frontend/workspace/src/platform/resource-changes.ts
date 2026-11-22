export const RESOURCE_KINDS = ["message", "agent", "work", "project", "space", "team", "account", "information", "resident", "automation", "system"] as const;
export type ResourceKind = typeof RESOURCE_KINDS[number];
export interface ResourceChange {
  readonly resource: ResourceKind;
  readonly id: string;
  readonly sequence: number;
}
export type ResourceStreamState = "idle" | "connecting" | "live" | "degraded";
export type ResourceNotice =
  | { readonly type: "state"; readonly state: ResourceStreamState; readonly epoch: number }
  | { readonly type: "reset"; readonly epoch: number }
  | { readonly type: "identity"; readonly epoch: number }
  | { readonly type: "change"; readonly change: ResourceChange; readonly epoch: number };
export interface ResourceChangeBridge {
  readonly owner: "main" | "page";
  state(): Promise<ResourceNotice>;
  observe(listener: (notice: ResourceNotice) => void): () => void;
}

export function isResourceChange(value: unknown): value is ResourceChange {
  if (!value || typeof value !== "object" || Array.isArray(value)
    || !("resource" in value) || !("id" in value) || !("sequence" in value)) return false;
  const record = value;
  return Object.keys(record).length === 3
    && RESOURCE_KINDS.some((kind) => kind === record.resource)
    && typeof record.id === "string" && record.id.length > 0 && record.id.length <= 4096
    && !/[\u0000-\u001f\u007f-\u009f]/u.test(record.id)
    && !Array.from(record.id).some((char) => { const code = char.codePointAt(0)!; return code >= 0xd800 && code <= 0xdfff; })
    && typeof record.sequence === "number" && Number.isSafeInteger(record.sequence) && record.sequence > 0;
}
