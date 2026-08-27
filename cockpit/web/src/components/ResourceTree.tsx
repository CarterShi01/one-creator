import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { DOMAINS, type DomainKey } from "../nav";
import {
  buildResourceNav,
  type ResourceNavGroup,
  type ResourceObjectRef,
} from "../resource-object";
import type { SpacePage } from "../../../contract/experience";
import type { DomainAttention } from "../attention";
import { ExceptionBadge } from "./ExceptionBadge";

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
  snapshot,
  activeDomain,
  selectedObject,
  attention,
  onSelectDomain,
  onSelectGroup,
  onSelectObject,
}: {
  snapshot: SpacePage;
  activeDomain: DomainKey | null;
  selectedObject: ResourceObjectRef | null;
  attention: Record<DomainKey, DomainAttention | null>;
  onSelectDomain: (domain: DomainKey) => void;
  onSelectGroup: (domain: DomainKey, group: string) => void;
  onSelectObject: (ref: ResourceObjectRef) => void;
}) {
  const [state, setState] = useState<TreeState>(readTreeState);
  // the resource tree is no longer narrowed by identity — isolation lives
  // on the data side, where the private side scopes a snapshot by principal
  const domains = DOMAINS;

  const updateState = (next: TreeState) => {
    setState(next);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  };

  const setDomainOpen = (domain: DomainKey, open: boolean) => {
    updateState({ ...state, domains: { ...state.domains, [domain]: open } });
  };

  const setGroupOpen = (domain: DomainKey, group: string, open: boolean) => {
    updateState({ ...state, groups: { ...state.groups, [`${domain}:${group}`]: open } });
  };

  return (
    <div className="oc-resource-tree">
      {domains.map((domain) => {
        const active = activeDomain === domain.key;
        const groups = buildResourceNav(snapshot, domain.key);
        const domainOpen = state.domains[domain.key] ?? active;
        const selectedGroup = selectedGroupFor(snapshot, domain.key, selectedObject);
        return (
          <div key={domain.key} className="oc-resource-domain-block">
            <div className="oc-resource-root">
              <TreeToggle
                open={domainOpen}
                label={`${domainOpen ? "收起" : "展开"}${domain.label}目录`}
                onToggle={() => setDomainOpen(domain.key, !domainOpen)}
              />
              <button
                type="button"
                onClick={() => {
                  setDomainOpen(domain.key, true);
                  onSelectDomain(domain.key);
                }}
                aria-current={active ? "page" : undefined}
                aria-label={domain.label}
                className="oc-rail-item oc-resource-domain"
              >
                <domain.Icon size={15} strokeWidth={1.75} aria-hidden className="flex-none" />
                <span className="flex-1 truncate">{domain.label}</span>
                {attention[domain.key] && (
                  <ExceptionBadge
                    severity={attention[domain.key]!.severity}
                    count={attention[domain.key]!.count}
                    label={`${attention[domain.key]!.count} 条${domain.label}关注项`}
                  />
                )}
              </button>
            </div>

            {domainOpen && (
              <div className="oc-resource-branch" aria-label={`${domain.label}目录`}>
                {groups.map((group) => {
                  const forceOpen = selectedGroup === group.key && selectedObject?.kind !== "area";
                  const defaultOpen = domain.key === "projects" || domain.key === "team";
                  const groupOpen = forceOpen || (state.groups[`${domain.key}:${group.key}`] ?? defaultOpen);
                  return (
                    <ResourceGroup
                      key={group.key}
                      domain={domain.key}
                      group={group}
                      open={groupOpen}
                      selectedObject={selectedObject}
                      onToggle={() => setGroupOpen(domain.key, group.key, !groupOpen)}
                      onSelectGroup={() => {
                        if (group.object) onSelectObject(group.object);
                        else onSelectGroup(domain.key, group.key);
                      }}
                      onSelectObject={onSelectObject}
                    />
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function ResourceGroup({
  domain,
  group,
  open,
  selectedObject,
  onToggle,
  onSelectGroup,
  onSelectObject,
}: {
  domain: DomainKey;
  group: ResourceNavGroup;
  open: boolean;
  selectedObject: ResourceObjectRef | null;
  onToggle: () => void;
  onSelectGroup: () => void;
  onSelectObject: (ref: ResourceObjectRef) => void;
}) {
  const selected = group.object
    ? selectedObject?.kind === group.object.kind && selectedObject.id === group.object.id
    : false;
  return (
    <div className="oc-resource-group">
      <div className="oc-resource-group-row">
        <TreeToggle
          open={open}
          label={`${open ? "收起" : "展开"}${group.label}`}
          onToggle={onToggle}
          hidden={group.children.length === 0}
        />
        <button
          type="button"
          onClick={onSelectGroup}
          aria-current={selected ? "page" : undefined}
          aria-label={group.label}
          className="oc-resource-node"
          title={group.label}
        >
          <span className="truncate">{group.label}</span>
          {group.children.length > 0 && <span className="mono oc-resource-count">{group.children.length}</span>}
        </button>
      </div>
      {open && group.children.length > 0 && (
        <div className="oc-resource-leaves">
          {group.children.map((leaf) => {
            const leafSelected = selectedObject?.kind === leaf.object.kind && selectedObject.id === leaf.object.id;
            return (
              <button
                key={leaf.key}
                type="button"
                onClick={() => onSelectObject(leaf.object)}
                aria-current={leafSelected ? "page" : undefined}
                aria-label={leaf.label}
                className="oc-resource-node oc-resource-leaf"
                title={leaf.label}
                data-domain={domain}
              >
                <span className="truncate">{leaf.label}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

function TreeToggle({
  open,
  label,
  onToggle,
  hidden = false,
}: {
  open: boolean;
  label: string;
  onToggle: () => void;
  hidden?: boolean;
}) {
  return (
    <button
      type="button"
      className="oc-resource-toggle"
      onClick={onToggle}
      aria-label={label}
      aria-expanded={hidden ? undefined : open}
      disabled={hidden}
      tabIndex={hidden ? -1 : 0}
    >
      {!hidden && <ChevronRight size={13} aria-hidden data-open={open ? "true" : "false"} />}
    </button>
  );
}

function selectedGroupFor(
  snapshot: SpacePage,
  domain: DomainKey,
  selected: ResourceObjectRef | null,
): string | null {
  if (!selected) return null;
  if (domain === "goals") {
    if (selected.kind === "area") return selected.id;
    if (selected.kind === "goal") return snapshot.goals.find((goal) => goal.slug === selected.id)?.area ?? "__orphan-goals";
  }
  if (domain === "projects" && selected.kind === "project") {
    return snapshot.projects.flatMap((group) => group.projects).find((project) => project.slug === selected.id)?.category ?? null;
  }
  if (domain === "team" && selected.kind === "role") {
    return snapshot.team.portal?.roster.find((role) => role.name === selected.id)?.division ?? null;
  }
  if (domain === "infra" && selected.kind === "infra") {
    return snapshot.infra.find((group) => group.items.some((item) => item.name === selected.id))?.category ?? null;
  }
  return null;
}
