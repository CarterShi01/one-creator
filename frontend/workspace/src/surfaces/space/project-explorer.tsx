import { useEffect, useMemo } from "react";
import { useQueries } from "@tanstack/react-query";
import { buildProjectTree, filterProjectTree, projectBreadcrumb, type ProjectTreeNode } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectDocumentEntry } from "@oc/contract/project-documents";
import { spaceQueries } from "@/query";
import { useWorkspaceUi } from "@/state";
import { AccessibleTree, type AccessibleTreeRow } from "@/ui";
import { ActionIcon } from "@/ui/enterprise";
import { useResourcePage } from "../resource";
import "./project-explorer.css";

/**
 * The explorer of an opened Project (resource-experience spec 7.1): the
 * project hierarchy, and inside the opened Project its 概况 and its folders and
 * pages, one tree. There is no 「全部项目」 row; the back arrow above is the way
 * to the first screen. Folders load when opened.
 */

const ROOT_LABEL: Readonly<Record<string, string>> = {
  notes: "笔记", resources: "资料", product: "产品", design: "设计", adr: "决策", research: "调研", runbook: "运行手册", reference: "参考",
};

export function displayName(name: string): string {
  return ROOT_LABEL[name] ?? name.replace(/\.md$/i, "");
}

export function relativeRef(project: string, ref: string): string {
  const prefix = `project://${project}/context/`;
  return ref.startsWith(prefix) ? decodeURIComponent(ref.slice(prefix.length)) : "";
}

export function projectResourceRef(project: string, path: string): string {
  return `project://${project}/context/${path.split("/").map(encodeURIComponent).join("/")}`;
}

function contains(nodes: readonly ProjectTreeNode<ProjectCard>[], slug: string): boolean {
  return nodes.some((node) => node.project.slug === slug || contains(node.children, slug));
}

/** The folder of the opened page or path and all its ancestors. */
function ancestors(path: string): readonly string[] {
  if (!path) return [];
  const parts = path.split("/");
  return parts.map((_, index) => parts.slice(0, index + 1).join("/"));
}

export function ProjectExplorerTree({ projects, selected, query, path, doc, onOpenProject, onOpenFolder, onOpenPage }: {
  readonly projects: readonly ProjectCard[];
  readonly selected: string;
  /** The explorer's search: filters the project hierarchy only. */
  readonly query: string;
  /** The opened folder (`path`) and page ref (`doc`) inside the selected Project. */
  readonly path: string;
  readonly doc: string;
  readonly onOpenProject: (slug: string) => void;
  /** Open (or, when already open, close) a folder. */
  readonly onOpenFolder: (rel: string, open: boolean) => void;
  readonly onOpenPage: (entry: ProjectDocumentEntry) => void;
}) {
  const page = useResourcePage();
  // A path an Agent just wrote, as the history records it (notes/resources directly, genres under documents/).
  const fresh = (rel: string) => Boolean(page?.fresh.has(`projects/${selected}/${rel}`) || page?.fresh.has(`projects/${selected}/documents/${rel}`));
  const tree = useMemo(() => buildProjectTree(projects), [projects]);
  const visible = useMemo(() => filterProjectTree(tree.roots, query,
    (project) => `${project.title} ${project.slug} ${project.description ?? ""} ${project.types.join(" ")} ${project.tags.join(" ")}`), [query, tree.roots]);
  const expandedIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const crumbs = useMemo(() => projectBreadcrumb(tree, selected), [selected, tree]);
  useEffect(() => {
    for (const project of crumbs.slice(0, -1)) setExpanded(`project:${project.slug}`, true);
  }, [crumbs, setExpanded]);
  // The opened folder and its ancestors stay open.
  useEffect(() => {
    for (const folder of ancestors(path)) setExpanded(`folder:${selected}:${folder}`, true);
  }, [path, selected, setExpanded]);

  // Every open folder of the selected Project, top level first: each is one listing read.
  const openFolders = useMemo(() => {
    const result = [""];
    const prefix = `folder:${selected}:`;
    for (const id of expandedIds) if (id.startsWith(prefix)) result.push(id.slice(prefix.length));
    return result.sort((a, b) => a.split("/").length - b.split("/").length || a.localeCompare(b));
  }, [expandedIds, selected]);
  const listings = useQueries({ queries: openFolders.map((folder) => ({ ...spaceQueries.resources(selected, folder), enabled: Boolean(selected) })) });
  const byFolder = new Map(openFolders.map((folder, index) => [folder, listings[index]] as const));

  const rows: AccessibleTreeRow[] = [];
  const actions = new Map<string, () => void>();
  const toggles = new Map<string, (open: boolean) => void>();
  const appendContent = (folder: string, depth: number) => {
    const listing = byFolder.get(folder);
    if (!listing || listing.isPending) {
      rows.push({ id: `pending:${folder}`, depth, label: "正在读取…", disabled: true, className: "oc-project-tree__note" });
      return;
    }
    if (listing.isError && !listing.data) {
      rows.push({ id: `failed:${folder}`, depth, label: "目录读取失败", disabled: true, className: "oc-project-tree__note" });
      return;
    }
    const entries = listing.data?.entries ?? [];
    if (!entries.length) {
      rows.push({ id: `empty:${folder}`, depth, label: folder ? "空目录" : "还没有资料", disabled: true, className: "oc-project-tree__note" });
      return;
    }
    for (const entry of entries) {
      const rel = relativeRef(selected, entry.ref);
      const isFolder = entry.kind !== "file";
      const id = isFolder ? `folder:${selected}:${rel}` : `page:${selected}:${rel}`;
      const open = isFolder && expandedIds.has(id);
      const current = isFolder ? !doc && rel === path : entry.ref === doc;
      rows.push({
        id, depth, label: displayName(entry.name), expandable: isFolder, expanded: open, selected: current,
        current: current ? "page" : undefined,
        icon: <ActionIcon name={isFolder ? open ? "folder-open" : "folder" : "file-text"} size={15} />,
        metadata: fresh(rel) ? <span className="oc-resource-new">新</span>
          : entry.metadata?.curation_state === "modified_after_curation" ? <span className="oc-tree-meta" title="提升后正文已修改">已修改</span>
          : entry.metadata?.doc_type ? <span className="oc-tree-meta">{entry.metadata.doc_type}</span> : undefined,
        className: "oc-project-tree__row", restorationKey: id,
        dataAttributes: { "data-explorer-row": id, "data-resource-path": rel, "data-kind": isFolder ? "folder" : "page" },
      });
      if (isFolder) {
        actions.set(id, () => { setExpanded(id, !open); onOpenFolder(rel, !open); });
        toggles.set(id, (next) => setExpanded(id, next));
      } else actions.set(id, () => onOpenPage(entry));
      if (open) appendContent(rel, depth + 1);
    }
    if (listing.data?.truncated) rows.push({
      id: `truncated:${folder}`, depth, label: "仅显示部分内容，请搜索定位", disabled: true, className: "oc-project-tree__note",
    });
  };

  const append = (nodes: readonly ProjectTreeNode<ProjectCard>[]) => {
    for (const node of nodes) {
      const slug = node.project.slug;
      const id = `project:${slug}`;
      const isSelected = slug === selected;
      const hasChildren = node.children.length > 0;
      const expanded = Boolean(query.trim()) || expandedIds.has(id) || contains(node.children, selected) || isSelected;
      const marker = node.detached || node.cyclic ? "!" : node.project.status === "paused" ? "已暂停" : node.project.status === "archived" ? "已归档"
        : node.project.types.includes("goal") ? "目标" : node.project.types.includes("area") ? "领域" : undefined;
      rows.push({
        id, depth: node.depth, label: node.project.title, ...(slug.toLowerCase() === node.project.title.toLowerCase() ? {} : { title: slug }),
        expandable: hasChildren || isSelected, expanded, selected: false, current: undefined,
        icon: <ActionIcon name={node.project.types.includes("goal") ? "target" : expanded && (hasChildren || isSelected) ? "folder-open" : "folder"} size={15} />,
        metadata: marker ? <span className="oc-tree-meta">{marker}</span> : undefined, className: "oc-project-tree__row oc-project-tree__project", restorationKey: id,
        dataAttributes: { "data-explorer-row": id, "data-project-row": slug },
      });
      actions.set(id, () => { if (hasChildren) setExpanded(id, true); onOpenProject(slug); });
      toggles.set(id, (next) => setExpanded(id, next));
      if (isSelected && expanded) {
        const overview = `overview:${slug}`;
        rows.push({ id: overview, depth: node.depth + 1, label: "概况", selected: !path && !doc, current: !path && !doc ? "page" : undefined,
          icon: <ActionIcon name="house" size={15} />, className: "oc-project-tree__row", dataAttributes: { "data-explorer-row": overview } });
        actions.set(overview, () => onOpenProject(slug));
        appendContent("", node.depth + 1);
      }
      if (expanded && hasChildren) append(node.children);
    }
  };
  append(visible);

  return <div className="oc-project-explorer">
    <AccessibleTree rows={rows} label="项目目录" onSelect={(id) => actions.get(id)?.()} onToggle={(id, next) => toggles.get(id)?.(next)} />
    {!visible.length ? <p className="oc-explorer__note">没有匹配的项目。</p> : null}
  </div>;
}
