import { useEffect, useMemo } from "react";
import { buildProjectTree, filterProjectTree, projectBreadcrumb, type ProjectTreeNode } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import { useWorkspaceUi } from "@/state";
import { AccessibleTree, type AccessibleTreeRow } from "@/ui";
import { ActionIcon } from "@/ui/enterprise";
import "./project-directory.css";

interface ProjectDirectoryProps {
  readonly projects: readonly ProjectCard[];
  readonly selected?: string;
  readonly query?: string;
  readonly label?: string;
  readonly includeAll?: boolean;
  readonly compact?: boolean;
  readonly onSelect: (slug: string) => void;
}

function contains(nodes: readonly ProjectTreeNode<ProjectCard>[], slug: string): boolean {
  return nodes.some((node) => node.project.slug === slug || contains(node.children, slug));
}

export function ProjectDirectory({ projects, selected = "", query = "", label = "项目目录", includeAll = false, compact = true, onSelect }: ProjectDirectoryProps) {
  const tree = useMemo(() => buildProjectTree(projects), [projects]);
  const visible = useMemo(() => filterProjectTree(tree.roots, query,
    (project) => `${project.title} ${project.slug} ${project.description ?? ""} ${project.types.join(" ")} ${project.tags.join(" ")}`), [query, tree.roots]);
  const expandedIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const path = useMemo(() => projectBreadcrumb(tree, selected), [selected, tree]);
  useEffect(() => {
    for (const project of path.slice(0, -1)) setExpanded(`project:${project.slug}`, true);
  }, [path, setExpanded]);

  const rows: Array<{ node: ProjectTreeNode<ProjectCard>; expanded: boolean }> = [];
  const append = (nodes: readonly ProjectTreeNode<ProjectCard>[]) => {
    for (const node of nodes) {
      const key = `project:${node.project.slug}`;
      const expanded = Boolean(query.trim()) || expandedIds.has(key) || contains(node.children, selected);
      rows.push({ node, expanded });
      if (expanded) append(node.children);
    }
  };
  append(visible);

  const treeRows: AccessibleTreeRow[] = [];
  const actions = new Map<string, () => void>();
  if (includeAll) {
    treeRows.push({ id: "all", depth: 0, label: "全部项目", selected: !selected, current: !selected ? "page" : undefined, icon: <ActionIcon name="house" size={15} />, className: "oc-project-tree__all", dataAttributes: { "data-explorer-row": "all", "data-project-row": "" } });
    actions.set("all", () => onSelect(""));
  }
  for (const { node, expanded } of rows) {
    const id = `project:${node.project.slug}`;
    const hasChildren = node.children.length > 0;
    const marker = node.detached || node.cyclic ? "!" : node.project.status !== "active" ? node.project.status : node.project.types.includes("goal") ? "目标" : node.project.types.includes("area") ? "领域" : undefined;
    treeRows.push({ id, depth: node.depth, label: node.project.title, ...(node.project.slug.toLowerCase() === node.project.title.toLowerCase() ? {} : { title: node.project.slug }), expandable: hasChildren, expanded, selected: selected === node.project.slug, current: selected === node.project.slug ? "page" : undefined, icon: <ActionIcon name={node.project.types.includes("goal") ? "target" : hasChildren && expanded ? "folder-open" : "folder"} size={15} />, metadata: marker, className: "oc-project-tree__row", restorationKey: id, dataAttributes: { "data-explorer-row": id, "data-project-row": node.project.slug } });
    actions.set(id, () => { if (hasChildren) setExpanded(id, true); onSelect(node.project.slug); });
  }

  return <section className="oc-project-directory" data-compact={compact || undefined} aria-label={label}>
    <div className="oc-project-tree">
      <AccessibleTree rows={treeRows} label={label} onSelect={(id) => actions.get(id)?.()} onToggle={(id, expanded) => setExpanded(id, expanded)} />
      {!rows.length ? <p>当前范围没有匹配的项目。</p> : null}
    </div>
  </section>;
}
