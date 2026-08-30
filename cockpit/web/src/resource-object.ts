import type { InfraCategory } from "./types";
import type { SpacePage } from "../../contract/experience";
import type { DomainKey } from "./nav";

export type ResourceObjectKind = "area" | "goal" | "project" | "role" | "team-resource" | "infra";

export interface ResourceObjectRef {
  kind: ResourceObjectKind;
  id: string;
}

const RESOURCE_OBJECT_KINDS = new Set<ResourceObjectKind>([
  "area",
  "goal",
  "project",
  "role",
  "team-resource",
  "infra",
]);

export function formatResourceObjectRef(ref: ResourceObjectRef): string {
  return `${ref.kind}:${ref.id}`;
}

export function parseResourceObjectRef(value: string): ResourceObjectRef | null {
  const separator = value.indexOf(":");
  if (separator <= 0) return null;
  const kind = value.slice(0, separator) as ResourceObjectKind;
  const id = value.slice(separator + 1).trim();
  if (!RESOURCE_OBJECT_KINDS.has(kind) || !id) return null;
  return { kind, id };
}

export function domainForResourceObject(ref: ResourceObjectRef): DomainKey {
  if (ref.kind === "area" || ref.kind === "goal") return "goals";
  if (ref.kind === "project") return "projects";
  if (ref.kind === "role" || ref.kind === "team-resource") return "team";
  return "infra";
}

export function routeForResourceObject(ref: ResourceObjectRef): Record<string, string> {
  return { v: "map", kind: domainForResourceObject(ref), obj: formatResourceObjectRef(ref) };
}

/** Compile a selected Cockpit object into the assistant's stable target URI. */
export function semanticRefForResourceObject(ref: ResourceObjectRef): string {
  if (ref.kind === "area" || ref.kind === "goal" || ref.kind === "project") {
    return `${ref.kind}://${ref.id}`;
  }
  if (ref.kind === "role") return `team://role/${ref.id}`;
  if (ref.kind === "team-resource") return `team://resource/${ref.id}`;
  return `infra://${ref.id}`;
}

export const PROJECT_CATEGORY_LABEL: Record<string, string> = {
  os: "OS 本体",
  venture: "创业产品",
  knowledge: "知识系统",
  growth: "个人成长",
  ops: "运营",
  lab: "实验",
};

const PROJECT_CATEGORY_ORDER = ["os", "venture", "knowledge", "growth", "ops", "lab"];

export const INFRA_NAV_ORDER: InfraCategory[] = ["机器", "手", "机制", "硬件", "账号"];

export const INFRA_NAV_LABEL: Record<InfraCategory, string> = {
  机器: "机器",
  手: "Hand",
  机制: "机制",
  硬件: "硬件",
  账号: "账号",
};

export interface ResourceNavLeaf {
  key: string;
  label: string;
  object: ResourceObjectRef;
}

export interface ResourceNavGroup {
  key: string;
  label: string;
  object?: ResourceObjectRef;
  children: ResourceNavLeaf[];
}

export function buildResourceNav(page: SpacePage, domain: DomainKey): ResourceNavGroup[] {
  if (domain === "goals") {
    const known = new Set(page.areas.map((area) => area.slug));
    const groups: ResourceNavGroup[] = page.areas.map((area) => ({
      key: area.slug,
      label: area.title,
      object: { kind: "area", id: area.slug } as ResourceObjectRef,
      children: page.goals
        .filter((goal) => goal.area === area.slug)
        .map((goal) => ({
          key: goal.slug,
          label: goal.title,
          object: { kind: "goal", id: goal.slug } as ResourceObjectRef,
        })),
    }));
    const orphans = page.goals.filter((goal) => !goal.area || !known.has(goal.area));
    if (orphans.length > 0) {
      groups.push({
        key: "__orphan-goals",
        label: "未归属目标",
        children: orphans.map((goal) => ({
          key: goal.slug,
          label: goal.title,
          object: { kind: "goal", id: goal.slug },
        })),
      });
    }
    return groups;
  }

  if (domain === "projects") {
    const projects = page.projects.flatMap((group) => group.projects);
    const categories = [...new Set(projects.map((project) => project.category))].sort((left, right) => {
      const leftIndex = PROJECT_CATEGORY_ORDER.indexOf(left);
      const rightIndex = PROJECT_CATEGORY_ORDER.indexOf(right);
      if (leftIndex < 0 && rightIndex < 0) return left.localeCompare(right);
      if (leftIndex < 0) return 1;
      if (rightIndex < 0) return -1;
      return leftIndex - rightIndex;
    });
    return categories.map((category) => ({
      key: category,
      label: PROJECT_CATEGORY_LABEL[category] ?? category,
      children: projects
        .filter((project) => project.category === category)
        .sort((left, right) => left.title.localeCompare(right.title))
        .map((project) => ({
          key: project.slug,
          label: project.title,
          object: { kind: "project", id: project.slug },
        })),
    }));
  }

  if (domain === "team") {
    const roles = page.team.portal?.roster ?? [];
    const labels = Object.fromEntries(page.team.divisions.map((division) => [division.key, division.label]));
    const divisions = [...new Set(roles.map((role) => role.division))].sort();
    return divisions.map((division) => ({
      key: division,
      label: labels[division] ?? division,
      children: roles
        .filter((role) => role.division === division)
        .sort((left, right) => left.name.localeCompare(right.name))
        .map((role) => ({
          key: role.name,
          label: role.name,
          object: { kind: "role", id: role.name },
        })),
    }));
  }

  const byCategory = new Map(page.infra.map((group) => [group.category, group]));
  return INFRA_NAV_ORDER.filter((category) => byCategory.has(category)).map((category) => ({
    key: category,
    label: INFRA_NAV_LABEL[category],
    children: [...(byCategory.get(category)?.items ?? [])]
      .sort((left, right) => left.name.localeCompare(right.name))
      .map((item) => ({
        key: item.name,
        label: item.name,
        object: { kind: "infra", id: item.name },
      })),
  }));
}
