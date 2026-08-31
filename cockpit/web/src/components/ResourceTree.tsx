import { useState } from "react";
import { DOMAINS, type DomainKey } from "../nav";
import {
  buildResourceNav,
  type ResourceObjectRef,
} from "../resource-object";
import type { SpacePage } from "../../../contract/experience";
import type { DomainAttention } from "../attention";
import { ExceptionBadge } from "./ExceptionBadge";
import { NavigationTree, type NavigationTreeItem } from "../ui";

const STORAGE_KEY = "oc-cockpit:resource-tree:v1";

type TreeState = {
  domains: Partial<Record<DomainKey, boolean>>;
  groups: Record<string, boolean>;
};

const EMPTY_STATE: TreeState = { domains: {}, groups: {} };

function readTreeState(): TreeState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return EMPTY_STATE;
    const parsed = JSON.parse(raw) as Partial<TreeState>;
    return {
      domains: parsed.domains ?? {},
      groups: parsed.groups ?? {},
    };
  } catch {
    return EMPTY_STATE;
  }
}

export function ResourceTree({
  page,
  activeDomain,
  selectedObject,
  attention,
  onSelectDomain,
  onSelectGroup,
  onSelectObject,
}: {
  page: SpacePage;
  activeDomain: DomainKey | null;
  selectedObject: ResourceObjectRef | null;
  attention: Record<DomainKey, DomainAttention | null>;
  onSelectDomain: (domain: DomainKey) => void;
  onSelectGroup: (domain: DomainKey, group: string) => void;
  onSelectObject: (ref: ResourceObjectRef) => void;
}) {
  const [state, setState] = useState<TreeState>(readTreeState);
  // the resource tree is no longer narrowed by identity — isolation lives
  // on the data side, where the private side scopes a page by principal
  const domains = DOMAINS;

  const updateState = (next: TreeState) => {
    setState(next);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  };

  const expanded = new Set<string>();
  const items: NavigationTreeItem[] = domains.map((domain) => {
    const groups = buildResourceNav(page, domain.key);
    const domainId = `domain:${domain.key}`;
    if (state.domains[domain.key] ?? activeDomain === domain.key) expanded.add(domainId);
    const selectedGroup = selectedGroupFor(page, domain.key, selectedObject);
    return {
      id: domainId,
      label: domain.label,
      icon: <domain.Icon size={15} strokeWidth={1.75} />,
      badge: attention[domain.key] ? <ExceptionBadge
        severity={attention[domain.key]!.severity}
        count={attention[domain.key]!.count}
        label={`${attention[domain.key]!.count} 条${domain.label}关注项`}
      /> : undefined,
      onAction: () => onSelectDomain(domain.key),
      children: groups.map((group) => {
        const groupId = `group:${domain.key}:${group.key}`;
        const forceOpen = selectedGroup === group.key && selectedObject?.kind !== "area";
        // Project groups are few and shallow; Team can contain dozens of
        // divisions and roles, so expanding every Team group on first visit
        // turns the global rail into an unscannable wall. Keep the active
        // domain visible, disclose Team groups on demand, and always reveal
        // the branch that owns a selected deep-link object.
        const defaultOpen = domain.key === "projects";
        if (forceOpen || (state.groups[`${domain.key}:${group.key}`] ?? defaultOpen)) expanded.add(groupId);
        return {
          id: groupId,
          label: group.label,
          meta: group.children.length > 0 ? group.children.length : undefined,
          onAction: () => group.object ? onSelectObject(group.object) : onSelectGroup(domain.key, group.key),
          children: group.children.map((leaf) => ({
            id: `leaf:${domain.key}:${leaf.object.kind}:${leaf.object.id}`,
            label: leaf.label,
            onAction: () => onSelectObject(leaf.object),
          })),
        };
      }),
    };
  });

  let selectedId = activeDomain ? `domain:${activeDomain}` : undefined;
  if (selectedObject && activeDomain) {
    const selectedGroup = selectedGroupFor(page, activeDomain, selectedObject);
    const group = buildResourceNav(page, activeDomain).find((item) => item.key === selectedGroup);
    selectedId = group?.object?.kind === selectedObject.kind && group.object.id === selectedObject.id
      ? `group:${activeDomain}:${group.key}`
      : `leaf:${activeDomain}:${selectedObject.kind}:${selectedObject.id}`;
  }

  return <NavigationTree
    items={items}
    selectedId={selectedId}
    expandedIds={expanded}
    ariaLabel="空间资源目录"
    onExpandedChange={(keys) => {
      const next: TreeState = { domains: {}, groups: {} };
      for (const domain of domains) {
        next.domains[domain.key] = keys.has(`domain:${domain.key}`);
        for (const group of buildResourceNav(page, domain.key)) {
          next.groups[`${domain.key}:${group.key}`] = keys.has(`group:${domain.key}:${group.key}`);
        }
      }
      updateState(next);
    }}
  />;
}

function selectedGroupFor(
  page: SpacePage,
  domain: DomainKey,
  selected: ResourceObjectRef | null,
): string | null {
  if (!selected) return null;
  if (domain === "goals") {
    if (selected.kind === "area") return selected.id;
    if (selected.kind === "goal") return page.goals.find((goal) => goal.slug === selected.id)?.area ?? "__orphan-goals";
  }
  if (domain === "projects" && selected.kind === "project") {
    return page.projects.flatMap((group) => group.projects).find((project) => project.slug === selected.id)?.category ?? null;
  }
  if (domain === "team" && selected.kind === "role") {
    return page.team.portal?.roster.find((role) => role.name === selected.id)?.division ?? null;
  }
  if (domain === "infra" && selected.kind === "infra") {
    return page.infra.find((group) => group.items.some((item) => item.name === selected.id))?.category ?? null;
  }
  return null;
}
