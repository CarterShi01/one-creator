import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { McpRoleMap } from "../../contract/role-map.js";

let cached: McpRoleMap | null = null;

function stable(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(stable);
  if (value != null && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>)
        // Match Python json.dumps(sort_keys=True): localeCompare is
        // locale-dependent and diverges once an upstream schema introduces
        // case-sensitive names such as a-win's App/Click properties.
        .sort(([left], [right]) => left < right ? -1 : left > right ? 1 : 0)
        .map(([key, item]) => [key, stable(item)]),
    );
  }
  return value;
}

function digest(value: unknown): string {
  return `sha256:${createHash("sha256").update(JSON.stringify(stable(value)), "utf8").digest("hex")}`;
}

function candidates(): string[] {
  const configured = process.env.OC_ROLE_MAP_PATH?.trim();
  return [
    ...(configured ? [resolve(configured)] : []),
    resolve(process.cwd(), "resources", "role-map", "current.v1.json"),
    resolve(process.cwd(), "panel", "resources", "role-map", "current.v1.json"),
    resolve(process.cwd(), "..", "panel", "resources", "role-map", "current.v1.json"),
  ];
}

export function loadRoleMap(): McpRoleMap {
  if (cached) return cached;
  const failures: string[] = [];
  for (const path of candidates()) {
    try {
      const value = JSON.parse(readFileSync(path, "utf8")) as McpRoleMap;
      if (value.schema !== "oc.mcp-role-map/1" || !Array.isArray(value.surfaces)) {
        throw new Error("schema mismatch");
      }
      const { content_digest: expected, ...body } = value;
      if (digest(body) !== expected) throw new Error("digest mismatch");
      cached = value;
      return value;
    } catch (error) {
      failures.push(`${path}: ${error instanceof Error ? error.message : String(error)}`);
    }
  }
  throw new Error(`MCP Role map unavailable: ${failures.join("; ")}`);
}
