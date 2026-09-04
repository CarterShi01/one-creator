import { useEffect, type MouseEvent } from "react";
import { NavigationIcon } from "@/ui/enterprise";
import { useWorkspaceUi } from "@/state";
import { navigationBranches, navigationLeafIsCurrent, type DomainId } from "./navigation.model";
import "./application-navigation.css";

export function ApplicationNavigation({ active, currentSurfaceId, collapsed, version, buildRevision, onNavigate }: {
  readonly active: DomainId;
  readonly currentSurfaceId: string;
  readonly collapsed: boolean;
  readonly version: string;
  readonly buildRevision: string;
  readonly onNavigate: (href: string, restoreFocus: boolean) => void;
}) {
  const expandedNodeIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setNodeExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  useEffect(() => { setNodeExpanded(`navigation:${active}`, true); }, [active, setNodeExpanded]);

  const follow = (event: MouseEvent<HTMLAnchorElement>, href: string, branchId?: DomainId) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (branchId) setNodeExpanded(`navigation:${branchId}`, true);
    onNavigate(href, event.detail === 0);
  };

  return <nav className="oc-application-navigation" aria-label="业务导航" data-collapsed={collapsed || undefined}>
    <div className="oc-application-navigation__scroll"><ul className="oc-application-navigation__domains">
      {navigationBranches.map((branch) => {
        const expanded = expandedNodeIds.has(`navigation:${branch.id}`);
        const current = branch.id === active;
        return <li key={branch.id} data-current={current || undefined}>
          <div className="oc-application-navigation__domain-row">
            <a href={branch.href} title={collapsed ? branch.label : undefined} onClick={(event) => follow(event, branch.href, branch.id)} aria-current={current && !branch.children.length ? "page" : undefined}>
              <NavigationIcon name={branch.icon} />
              <span>{branch.label}</span>
            </a>
            {!collapsed && branch.children.length ? <button type="button" aria-label={`${expanded ? "收起" : "展开"}${branch.label}`} aria-expanded={expanded} onClick={() => setNodeExpanded(`navigation:${branch.id}`, !expanded)}><span aria-hidden>⌄</span></button> : null}
          </div>
          {!collapsed && expanded && branch.children.length ? <ul className="oc-application-navigation__sections">
            {branch.children.map((item) => <li key={item.id}>
              <a href={item.href} aria-current={navigationLeafIsCurrent(item, currentSurfaceId) ? "page" : undefined} onClick={(event) => follow(event, item.href)}>
                <span>{item.label}</span><small>{item.description}</small>
              </a>
            </li>)}
          </ul> : null}
        </li>;
      })}
    </ul></div>
    <footer className="oc-application-navigation__version" title={`OC ${version} · build ${buildRevision}`}>
      <span aria-hidden>OC</span><div><strong>{version}</strong><small>{buildRevision === "local" ? "LOCAL BUILD" : `BUILD ${buildRevision.slice(0, 10)}`}</small></div>
    </footer>
  </nav>;
}
