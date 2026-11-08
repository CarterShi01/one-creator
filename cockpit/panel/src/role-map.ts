import { createHash } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { resolve } from "node:path";
import type { ContextureNodeCatalogV1, McpRoleMap } from "../../contract/role-map.js";

interface CachedRoleMap {
  readonly path: string;
  readonly stamp: string;
  readonly digest: string;
  readonly value: McpRoleMap;
}

let cached: CachedRoleMap | null = null;

function compareCodePoints(left: string, right: string): number {
  const leftPoints = Array.from(left, (value) => value.codePointAt(0)!);
  const rightPoints = Array.from(right, (value) => value.codePointAt(0)!);
  for (let index = 0; index < Math.min(leftPoints.length, rightPoints.length); index += 1) {
    const difference = leftPoints[index]! - rightPoints[index]!;
    if (difference !== 0) return difference;
  }
  return leftPoints.length - rightPoints.length;
}

function stable(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(stable);
  if (value != null && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>)
        .sort(([left], [right]) => compareCodePoints(left, right))
        .map(([key, item]) => [key, stable(item)]),
    );
  }
  return value;
}

function digest(value: unknown): string {
  return `sha256:${createHash("sha256").update(JSON.stringify(stable(value)), "utf8").digest("hex")}`;
}

function record(value: unknown, label: string): Record<string, unknown> {
  if (value == null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${label} must be an object`);
  }
  return value as Record<string, unknown>;
}

function array(value: unknown, label: string): unknown[] {
  if (!Array.isArray(value)) throw new Error(`${label} must be an array`);
  return value;
}

function text(value: unknown, label: string): string {
  if (typeof value !== "string" || value.length === 0) {
    throw new Error(`${label} must be a non-empty string`);
  }
  return value;
}

function ref(value: unknown, label: string): string {
  const result = text(value, label);
  if (!/^[^/]+(?:\/[^/]+)*$/.test(result)) throw new Error(`${label} is not a canonical ref`);
  return result;
}

function stringArray(value: unknown, label: string, refs = false): string[] {
  const result = array(value, label).map((item, index) => (
    refs ? ref(item, `${label}[${index}]`) : text(item, `${label}[${index}]`)
  ));
  if (new Set(result).size !== result.length) throw new Error(`${label} contains duplicates`);
  return result;
}

function candidates(): string[] {
  const configured = process.env.OC_ROLE_MAP_PATH?.trim();
  if (configured) return [resolve(configured)];
  return [
    resolve(process.cwd(), "resources", "role-map", "current.v2.json"),
    resolve(process.cwd(), "panel", "resources", "role-map", "current.v2.json"),
    resolve(process.cwd(), "..", "panel", "resources", "role-map", "current.v2.json"),
  ];
}

function verifyCatalog(raw: unknown, surfaceId: string): ContextureNodeCatalogV1 {
  const value = record(raw, `surface ${surfaceId} catalog`);
  if (value.schema !== "contexture.node-catalog/v1" || !Array.isArray(value.nodes)) {
    throw new Error(`surface ${surfaceId} catalog schema mismatch`);
  }
  const { content_digest: expected, ...body } = value;
  if (typeof expected !== "string") throw new Error(`surface ${surfaceId} inner digest missing`);
  if (digest(body) !== expected) throw new Error(`surface ${surfaceId} inner digest mismatch`);

  const application = record(value.application, `surface ${surfaceId} application`);
  text(application.name, `surface ${surfaceId} application.name`);
  if (application.mode !== "runtime" && application.mode !== "disclosure-only") {
    throw new Error(`surface ${surfaceId} application mode mismatch`);
  }
  if (!(["application", "model", "surface"] as unknown[]).includes(application.view)) {
    throw new Error(`surface ${surfaceId} application view mismatch`);
  }
  if (application.detail !== "summary" && application.detail !== "definition") {
    throw new Error(`surface ${surfaceId} application detail mismatch`);
  }
  if (typeof application.execution_bound !== "boolean"
      || (application.mode === "runtime") !== application.execution_bound) {
    throw new Error(`surface ${surfaceId} execution binding mismatch`);
  }

  const counts = record(value.counts, `surface ${surfaceId} counts`);
  const nodes = value.nodes.map((item, index) => record(item, `surface ${surfaceId} nodes[${index}]`));
  const byRef = new Map<string, Record<string, unknown>>();
  const actualCounts = { role: 0, skill: 0, tool: 0 };
  for (const [index, node] of nodes.entries()) {
    const nodeRef = ref(node.ref, `surface ${surfaceId} nodes[${index}].ref`);
    if (byRef.has(nodeRef)) throw new Error(`surface ${surfaceId} duplicate node ref ${nodeRef}`);
    byRef.set(nodeRef, node);
    if (node.kind !== "role" && node.kind !== "skill" && node.kind !== "tool") {
      throw new Error(`surface ${surfaceId} node ${nodeRef} kind mismatch`);
    }
    actualCounts[node.kind] += 1;
    text(node.name, `surface ${surfaceId} node ${nodeRef} name`);
    text(node.description, `surface ${surfaceId} node ${nodeRef} description`);
    if (node.plane !== "model" && node.plane !== "prompt") {
      throw new Error(`surface ${surfaceId} node ${nodeRef} plane mismatch`);
    }
    if (node.parent_ref !== null) ref(node.parent_ref, `surface ${surfaceId} node ${nodeRef} parent_ref`);
    if (!Number.isInteger(node.ordinal) || (node.ordinal as number) < 0) {
      throw new Error(`surface ${surfaceId} node ${nodeRef} ordinal mismatch`);
    }
    array(node.members, `surface ${surfaceId} node ${nodeRef} members`);
    stringArray(node.uses, `surface ${surfaceId} node ${nodeRef} uses`, true);
    stringArray(node.dependents, `surface ${surfaceId} node ${nodeRef} dependents`, true);
    const extensions = record(node.extensions, `surface ${surfaceId} node ${nodeRef} extensions`);
    for (const [namespace, extension] of Object.entries(extensions)) {
      if (!/^[^/]+\/.+$/.test(namespace)) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} extension namespace mismatch`);
      }
      record(extension, `surface ${surfaceId} node ${nodeRef} extension ${namespace}`);
    }

    for (const definitionKind of ["role", "skill", "tool"] as const) {
      const expectedDefinition = application.detail === "definition" && definitionKind === node.kind;
      if (expectedDefinition) record(node[definitionKind], `surface ${surfaceId} node ${nodeRef} ${definitionKind}`);
      else if (node[definitionKind] !== null) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} definition/detail mismatch`);
      }
    }
    if (application.detail === "definition" && node.kind === "tool") {
      const tool = record(node.tool, `surface ${surfaceId} node ${nodeRef} tool`);
      if (tool.execution_available !== application.execution_bound) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} tool execution mismatch`);
      }
      if (application.execution_bound) {
        if (typeof tool.read_only !== "boolean") {
          throw new Error(`surface ${surfaceId} node ${nodeRef} tool read_only mismatch`);
        }
        record(tool.input_schema, `surface ${surfaceId} node ${nodeRef} input_schema`);
      } else if ("read_only" in tool || "input_schema" in tool) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} invents an unbound Tool contract`);
      }
    }
  }

  for (const kind of ["role", "skill", "tool"] as const) {
    if (counts[kind] !== actualCounts[kind]) {
      throw new Error(`surface ${surfaceId} ${kind} count mismatch`);
    }
  }
  const roots = stringArray(value.roots, `surface ${surfaceId} roots`, true);
  const parentless = nodes.filter((node) => node.parent_ref === null).map((node) => String(node.ref));
  if (roots.length !== parentless.length || roots.some((item) => !parentless.includes(item))) {
    throw new Error(`surface ${surfaceId} roots/parents mismatch`);
  }
  for (const [index, rootRef] of roots.entries()) {
    const rootNode = byRef.get(rootRef);
    if (rootNode == null || rootNode.ordinal !== index) {
      throw new Error(`surface ${surfaceId} root ${rootRef} ordinal mismatch`);
    }
  }

  const slotKind = { pre_process: "role", child: "role", post_process: "role", skill: "skill", tool: "tool" } as const;
  for (const [nodeRef, node] of byRef) {
    const members = array(node.members, `surface ${surfaceId} node ${nodeRef} members`);
    if (node.kind !== "role" && members.length > 0) {
      throw new Error(`surface ${surfaceId} non-Role ${nodeRef} has members`);
    }
    const memberRefs = new Set<string>();
    for (const [index, item] of members.entries()) {
      const member = record(item, `surface ${surfaceId} node ${nodeRef} member`);
      const memberRef = ref(member.ref, `surface ${surfaceId} node ${nodeRef} member.ref`);
      if (memberRefs.has(memberRef)) throw new Error(`surface ${surfaceId} node ${nodeRef} repeats member ${memberRef}`);
      memberRefs.add(memberRef);
      if (typeof member.slot !== "string" || !(member.slot in slotKind)
          || member.kind !== slotKind[member.slot as keyof typeof slotKind]) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} member ${memberRef} slot mismatch`);
      }
      const target = byRef.get(memberRef);
      if (target == null || target.parent_ref !== nodeRef || target.kind !== member.kind || target.ordinal !== index) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} member ${memberRef} target mismatch`);
      }
    }
    if (node.parent_ref !== null) {
      const parent = byRef.get(String(node.parent_ref));
      const occurrences = parent == null ? [] : array(parent.members, "parent members")
        .filter((item) => record(item, "parent member").ref === nodeRef);
      if (parent?.kind !== "role" || occurrences.length !== 1) {
        throw new Error(`surface ${surfaceId} node ${nodeRef} parent linkage mismatch`);
      }
    }
    for (const targetRef of stringArray(node.uses, `surface ${surfaceId} node ${nodeRef} uses`, true)) {
      const target = byRef.get(targetRef);
      if (target == null || !stringArray(target.dependents, "target dependents", true).includes(nodeRef)) {
        throw new Error(`surface ${surfaceId} uses edge ${nodeRef} -> ${targetRef} is not reciprocal`);
      }
    }
    for (const sourceRef of stringArray(node.dependents, `surface ${surfaceId} node ${nodeRef} dependents`, true)) {
      const source = byRef.get(sourceRef);
      if (source == null || !stringArray(source.uses, "source uses", true).includes(nodeRef)) {
        throw new Error(`surface ${surfaceId} dependent edge ${sourceRef} -> ${nodeRef} is not reciprocal`);
      }
    }
  }
  return value as unknown as ContextureNodeCatalogV1;
}

function parseRoleMap(source: string): McpRoleMap {
  const value = record(JSON.parse(source), "Role map");
  if (value.schema !== "oc.mcp-role-map/2" || !Array.isArray(value.surfaces)) {
    throw new Error("outer schema mismatch; expected oc.mcp-role-map/2");
  }
  const { content_digest: expected, ...body } = value;
  if (typeof expected !== "string") throw new Error("outer digest missing");
  if (digest(body) !== expected) throw new Error("outer digest mismatch");
  const ids = new Set<string>();
  for (const [index, item] of value.surfaces.entries()) {
    const surface = record(item, `surface[${index}]`);
    if (surface.id !== "runtime" && surface.id !== "architecture") {
      throw new Error(`surface[${index}] id mismatch`);
    }
    if (ids.has(surface.id)) throw new Error(`duplicate surface ${surface.id}`);
    ids.add(surface.id);
    text(surface.label, `surface ${surface.id} label`);
    text(surface.server_ref, `surface ${surface.id} server_ref`);
    text(surface.endpoint, `surface ${surface.id} endpoint`);
    stringArray(surface.gateway_tools, `surface ${surface.id} gateway_tools`);
    stringArray(surface.prompts, `surface ${surface.id} prompts`);
    if (surface.execution !== (surface.id === "runtime" ? "runtime" : "disclosure-only")) {
      throw new Error(`surface ${surface.id} execution mismatch`);
    }
    const catalog = verifyCatalog(surface.catalog, surface.id);
    if (catalog.application.mode !== surface.execution) {
      throw new Error(`surface ${surface.id} catalog mode mismatch`);
    }
  }
  if (ids.size !== 2 || !ids.has("runtime") || !ids.has("architecture")) {
    throw new Error("Role map must contain runtime and architecture surfaces");
  }
  return value as unknown as McpRoleMap;
}

export function loadRoleMap(): McpRoleMap {
  const failures: string[] = [];
  for (const path of candidates()) {
    try {
      const stat = statSync(path);
      const stamp = `${stat.mtimeMs}:${stat.size}`;
      if (cached?.path === path && cached.stamp === stamp) return cached.value;
      const value = parseRoleMap(readFileSync(path, "utf8"));
      cached = { path, stamp, digest: value.content_digest, value };
      return value;
    } catch (error) {
      failures.push(`${path}: ${error instanceof Error ? error.message : String(error)}`);
    }
  }
  throw new Error(`MCP Role map unavailable: ${failures.join("; ")}`);
}

/**
 * B5: replace the Runtime surface with the one OC App serves from its active
 * managed generation. The Architecture surface stays the reviewed static one.
 * The served catalog passes the same strict validation as the offline file.
 */
export function withServedRuntime(staticMap: McpRoleMap, served: unknown): McpRoleMap {
  const envelope = record(served, "served Runtime surface");
  if (envelope.schema !== "oc.mcp-role-map-surface/1") throw new Error("served Runtime surface schema mismatch");
  const surface = record(envelope.surface, "served Runtime surface");
  if (surface.id !== "runtime") throw new Error("served surface must be the Runtime surface");
  const architecture = staticMap.surfaces.filter((item) => item.id === "architecture");
  const body = { schema: "oc.mcp-role-map/2", surfaces: [surface, ...architecture] };
  return parseRoleMap(JSON.stringify({ ...body, content_digest: digest(body) }));
}

export function resetRoleMapCacheForTests(): void {
  cached = null;
}
