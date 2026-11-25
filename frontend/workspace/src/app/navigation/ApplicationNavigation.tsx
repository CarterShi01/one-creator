import { useEffect, type MouseEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { AttentionMark } from "@/ui";
import { NavigationIcon } from "@/ui/enterprise";
import { hubQueries, useAfterFirstPaint } from "@/query";
import { useWorkspaceUi } from "@/state";
import { activeNavigationPath, navigationNodeIsCurrent, type DomainId, type NavigationBranch, type NavigationNode } from "./navigation.model";
import "./application-navigation.css";

const Chevron = () => <span aria-hidden><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="m4 6 4 4 4-4" /></svg></span>;

export function ApplicationNavigation({ active, currentSurfaceId, collapsed, version, buildRevision, branches, onNavigate, presentation = "browser", expandedDomain, onExpandDomain }: {
  /** Null on 应用设置 and 连接, which belong to no module. */
  readonly active: DomainId | null;
  readonly currentSurfaceId: string;
  readonly collapsed: boolean;
  readonly version: string;
  readonly buildRevision: string;
  readonly branches: readonly NavigationBranch[];
  readonly onNavigate: (href: string, restoreFocus: boolean) => void;
  readonly presentation?: "browser" | "desktop";
  readonly expandedDomain?: DomainId | undefined;
  readonly onExpandDomain?: (domain: DomainId | undefined) => void;
}) {
  // What waits for the person in each module, and where an Agent changed
  // something they have not looked at yet. Missing data shows no mark.
  const attentionReady = useAfterFirstPaint();
  const attention = useQuery({ ...hubQueries.attention(), enabled: attentionReady }).data?.modules;
  const mark = (node: NavigationNode) => node.attention && attention?.[node.attention]
    ? <AttentionMark waiting={attention[node.attention].waiting} unseen={attention[node.attention].unseen} /> : null;
  const expandedNodeIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setNodeExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  useEffect(() => {
    if (!active) return;
    setNodeExpanded(`navigation:${active}`, true);
    const branch = branches.find((item) => item.id === active);
    for (const node of branch ? activeNavigationPath(branch, currentSurfaceId).slice(0, -1) : []) {
      setNodeExpanded(`navigation:${active}:${node.id}`, true);
    }
  }, [active, branches, currentSurfaceId, setNodeExpanded]);

  const follow = (event: MouseEvent<HTMLAnchorElement>, href: string, expansionKey?: string, domain?: DomainId) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (domain && onExpandDomain) onExpandDomain(domain);
    else if (expansionKey) setNodeExpanded(expansionKey, true);
    onNavigate(href, event.detail === 0);
  };

  const renderNodes = (nodes: readonly NavigationNode[], branchId: DomainId, depth: number) => <ul className="oc-application-navigation__sections" data-depth={depth}>
    {nodes.map((item) => {
      const children = item.children ?? [];
      const key = `navigation:${branchId}:${item.id}`;
      const expanded = expandedNodeIds.has(key);
      const current = navigationNodeIsCurrent(item, currentSurfaceId);
      return <li key={item.id} data-current={current || undefined}>
        <div className="oc-application-navigation__section-row">
          <a href={item.href} data-navigation-id={item.id} aria-current={current && !children.length ? "page" : undefined} onClick={(event) => follow(event, item.href, children.length ? key : undefined)}><span>{item.label}</span></a>
          {mark(item)}
          {children.length ? <button type="button" aria-label={`${expanded ? "收起" : "展开"}${item.label}`} aria-expanded={expanded} onClick={() => setNodeExpanded(key, !expanded)}><Chevron /></button> : null}
        </div>
        {children.length && expanded ? renderNodes(children, branchId, depth + 1) : null}
      </li>;
    })}
  </ul>;

  return <nav className="oc-application-navigation" aria-label="业务导航" data-collapsed={collapsed || undefined} data-presentation={presentation}>
    <div className="oc-application-navigation__scroll"><ul className="oc-application-navigation__domains">
      {branches.map((branch) => {
        const key = `navigation:${branch.id}`;
        const expanded = onExpandDomain ? expandedDomain === branch.id : expandedNodeIds.has(key);
        const current = branch.id === active;
        return <li key={branch.id} data-current={current || undefined}>
          <div className="oc-application-navigation__domain-row">
            <a href={branch.href} data-navigation-id={branch.id} title={branch.label} onClick={(event) => follow(event, branch.href, key, branch.id)} aria-current={current && !branch.children.length ? "page" : undefined}>
              <NavigationIcon name={branch.icon} /><span>{branch.label}</span>
            </a>
            {mark(branch)}
            {!collapsed && branch.children.length ? <button type="button" aria-label={`${expanded ? "收起" : "展开"}${branch.label}`} aria-expanded={expanded} onClick={() => onExpandDomain ? onExpandDomain(expanded ? undefined : branch.id) : setNodeExpanded(key, !expanded)}><Chevron /></button> : null}
          </div>
          {!collapsed && expanded && branch.children.length ? renderNodes(branch.children, branch.id, 1) : null}
        </li>;
      })}
    </ul></div>
    {presentation !== "desktop" ? <footer className="oc-application-navigation__version" title={`OC ${version} · build ${buildRevision}`}>
      <small>版本 {version}</small>
    </footer> : null}
  </nav>;
}
