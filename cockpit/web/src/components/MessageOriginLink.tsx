import type { MessageItem } from "../types";
import { RouteLink } from "./RouteLink";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施", notebook: "笔记" } as const;

function routeForOrigin(origin: NonNullable<MessageItem["origin"]>): Record<string, string> {
  if (origin.kind === "project") {
    return { v: "map", kind: "projects", obj: `project:${origin.slug}` };
  }
  if (origin.kind === "infra") {
    return { v: "map", kind: "infra", obj: `infra:${origin.slug}` };
  }
  if (origin.kind === "team") {
    return { v: "map", kind: "team", q: origin.slug };
  }
  return { v: "memory", knowledge: "notebook", note: origin.slug === "notebook" ? "" : origin.slug };
}

/** The message's provenance is a return path, not decorative metadata. */
export function MessageOriginLink({ origin }: { origin: NonNullable<MessageItem["origin"]> }) {
  const route = routeForOrigin(origin);
  return (
    <RouteLink
      className="oc-tag"
      route={route}
      title={`返回${ORIGIN_KIND_LABEL[origin.kind]}：${origin.label}`}
    >
      {origin.label} →
    </RouteLink>
  );
}
