export interface RoleMapSource {
  readonly key: string;
  readonly owner: string;
  readonly classification: string;
  readonly source: string;
}

export type ContextureNodeKind = "role" | "skill" | "tool";
export type ContextureMemberSlot = "pre_process" | "child" | "post_process" | "skill" | "tool";

export interface ContextureMemberDescriptorV1 {
  readonly ref: string;
  readonly kind: ContextureNodeKind;
  readonly slot: ContextureMemberSlot;
}

export interface ContextureRoleDefinitionV1 {
  readonly authored_instructions: string;
  readonly effective_instructions: string;
  readonly pre_process_ref: string | null;
  readonly post_process_ref: string | null;
}

export interface ContextureSkillDefinitionV1 {
  readonly authored_instructions: string;
  readonly effective_instructions: string;
}

export interface ContextureToolDefinitionV1 {
  readonly execution_available: boolean;
  readonly read_only?: boolean;
  readonly input_schema?: Readonly<Record<string, unknown>>;
}

export interface ContextureNodeDescriptorV1 {
  readonly ref: string;
  readonly kind: ContextureNodeKind;
  readonly name: string;
  readonly description: string;
  readonly presentation: { readonly title: string; readonly description?: string } | null;
  readonly plane: "model" | "prompt";
  readonly parent_ref: string | null;
  readonly ordinal: number;
  readonly members: readonly ContextureMemberDescriptorV1[];
  readonly uses: readonly string[];
  readonly dependents: readonly string[];
  readonly role: ContextureRoleDefinitionV1 | null;
  readonly skill: ContextureSkillDefinitionV1 | null;
  readonly tool: ContextureToolDefinitionV1 | null;
  readonly extensions: Readonly<Record<string, unknown>>;
}

export interface ContextureNodeCatalogV1 {
  readonly schema: "contexture.node-catalog/v1";
  readonly content_digest: string;
  readonly application: {
    readonly name: string;
    readonly mode: "runtime" | "disclosure-only";
    readonly view: "application" | "model" | "surface";
    readonly detail: "summary" | "definition";
    readonly locale: string | null;
    readonly execution_bound: boolean;
  };
  readonly roots: readonly string[];
  readonly counts: { readonly role: number; readonly skill: number; readonly tool: number };
  readonly nodes: readonly ContextureNodeDescriptorV1[];
}

export interface McpRoleSurface {
  readonly id: "runtime" | "architecture";
  readonly label: string;
  readonly server_ref: string;
  readonly endpoint: string;
  readonly execution: "runtime" | "disclosure-only";
  readonly gateway_tools: readonly string[];
  readonly prompts: readonly string[];
  readonly catalog: ContextureNodeCatalogV1;
}

export interface McpRoleMap {
  readonly schema: "oc.mcp-role-map/2";
  readonly content_digest: string;
  readonly surfaces: readonly McpRoleSurface[];
}

export function catalogByRef(catalog: ContextureNodeCatalogV1): ReadonlyMap<string, ContextureNodeDescriptorV1> {
  return new Map(catalog.nodes.map((node) => [node.ref, node]));
}

export function catalogRoots(catalog: ContextureNodeCatalogV1): readonly ContextureNodeDescriptorV1[] {
  const nodes = catalogByRef(catalog);
  return catalog.roots.flatMap((ref) => {
    const node = nodes.get(ref);
    return node ? [node] : [];
  });
}

export function catalogChildren(
  catalog: ContextureNodeCatalogV1,
  ref: string,
  options: { readonly kind?: ContextureNodeKind; readonly slot?: ContextureMemberSlot } = {},
): readonly ContextureNodeDescriptorV1[] {
  const nodes = catalogByRef(catalog);
  return (nodes.get(ref)?.members ?? []).flatMap((member) => {
    if (options.kind && member.kind !== options.kind) return [];
    if (options.slot && member.slot !== options.slot) return [];
    const node = nodes.get(member.ref);
    return node ? [node] : [];
  });
}

export function catalogInstructions(node: ContextureNodeDescriptorV1): string {
  return node.role?.effective_instructions ?? node.skill?.effective_instructions ?? "";
}

export function catalogAuthoredInstructions(node: ContextureNodeDescriptorV1): string {
  return node.role?.authored_instructions ?? node.skill?.authored_instructions ?? "";
}

export function catalogSources(node: ContextureNodeDescriptorV1): readonly RoleMapSource[] {
  const extension = node.extensions["one-creator/source"];
  if (extension == null || typeof extension !== "object" || Array.isArray(extension)) return [];
  const items = (extension as { readonly items?: unknown }).items;
  if (!Array.isArray(items)) return [];
  return items.filter((item): item is RoleMapSource => {
    if (item == null || typeof item !== "object" || Array.isArray(item)) return false;
    const value = item as Record<string, unknown>;
    return ["key", "owner", "classification", "source"].every((key) => typeof value[key] === "string");
  });
}

export function catalogSearchText(node: ContextureNodeDescriptorV1): string {
  return [
    node.ref,
    node.name,
    node.description,
    node.presentation?.title ?? "",
    node.presentation?.description ?? "",
    catalogAuthoredInstructions(node),
    catalogInstructions(node),
    node.tool == null ? "" : JSON.stringify(node.tool),
    ...node.members.flatMap((member) => [member.ref, member.kind, member.slot]),
    ...node.uses,
    ...node.dependents,
    ...catalogSources(node).flatMap((source) => [source.key, source.owner, source.classification, source.source]),
  ].join(" ").toLocaleLowerCase();
}
