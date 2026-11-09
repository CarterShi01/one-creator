import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { buildProjectTree, filterProjectTree, projectBreadcrumb, type ProjectTreeNode, type RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectDocumentEntry } from "@oc/contract/project-documents";
import { DESKTOP_PROJECT_DIRECTORY_NODE, useWorkspaceUi } from "@/state";
import { getWorkspacePresentation } from "@/platform/presentation";
import { AccessibleTree, type AccessibleTreeRow } from "@/ui";
import "./project-directory.css";

interface ProjectDirectoryProps {
  readonly projects: readonly ProjectCard[];
  readonly selected?: string;
  readonly query?: string;
  readonly label?: string;
  readonly includeAll?: boolean;
  readonly compact?: boolean;
  readonly showContext?: boolean;
  readonly resources?: {
    readonly project: string;
    readonly path: string;
    readonly selectedRef?: string;
    readonly entries: readonly ProjectDocumentEntry[];
    readonly pending?: boolean;
    readonly error?: string;
    readonly onPath: (path: string) => void;
    readonly onOpen: (entry: ProjectDocumentEntry) => void;
  };
  readonly onSelect: (slug: string) => void;
}

function contains(nodes: readonly ProjectTreeNode<ProjectCard>[], slug: string): boolean {
  return nodes.some((node) => node.project.slug === slug || contains(node.children, slug));
}

export function ProjectDirectory({ projects, selected = "", query = "", label = "项目目录", includeAll = false, compact = true, showContext = true, resources, onSelect }: ProjectDirectoryProps) {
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

  const resourceParts = resources?.path.split("/").filter(Boolean) ?? [];
  const resourceDepth = (rows.find(({ node }) => node.project.slug === resources?.project)?.node.depth ?? 0) + 1;
  const treeRows: AccessibleTreeRow[] = [];
  const actions = new Map<string, () => void>();
  if (includeAll) {
    treeRows.push({ id: "all", depth: 0, label: "全部项目", secondary: "聚合工作", selected: !selected, current: !selected ? "page" : undefined, icon: "⌂", className: "oc-project-tree__all", dataAttributes: { "data-explorer-row": "all", "data-project-row": "" } });
    actions.set("all", () => onSelect(""));
  }
  for (const { node, expanded } of rows) {
    const id = `project:${node.project.slug}`;
    const hasResourceChildren = resources?.project === node.project.slug;
    const hasChildren = node.children.length > 0 || hasResourceChildren;
    const marker = node.detached || node.cyclic ? "!" : node.project.status !== "active" ? node.project.status : node.project.types.includes("goal") ? "目标" : node.project.types.includes("area") ? "领域" : undefined;
    treeRows.push({ id, depth: node.depth, label: node.project.title, secondary: node.project.slug, expandable: hasChildren, expanded: expanded || hasResourceChildren, selected: selected === node.project.slug && !resources?.selectedRef, current: selected === node.project.slug && !resources?.selectedRef ? "page" : undefined, icon: "□", metadata: marker, className: "oc-project-tree__row", restorationKey: id, dataAttributes: { "data-explorer-row": id, "data-project-row": node.project.slug } });
    actions.set(id, () => { if (hasChildren) setExpanded(id, true); onSelect(node.project.slug); });
    if (!hasResourceChildren) continue;
    resourceParts.forEach((part, index) => {
      const resourcePath = resourceParts.slice(0, index + 1).join("/");
      const rowId = `path:${resourcePath}`;
      treeRows.push({ id: rowId, depth: resourceDepth + index, label: part, secondary: "目录", expandable: true, expanded: true, selected: !resources!.selectedRef && index === resourceParts.length - 1, current: !resources!.selectedRef && index === resourceParts.length - 1 ? "page" : undefined, icon: "◇", className: "oc-project-tree__resource", dataAttributes: { "data-explorer-row": rowId, "data-resource-path": resourcePath } });
      actions.set(rowId, () => resources!.onPath(resourcePath));
    });
    if (!resources!.pending && !resources!.error) for (const resource of resources!.entries) {
      const rowId = `resource:${resource.ref}`;
      treeRows.push({ id: rowId, depth: resourceDepth + resourceParts.length, label: resource.name, secondary: resource.enabled === false ? "未启用" : resource.kind === "file" ? "页面" : "目录", expandable: resource.kind !== "file", expanded: false, selected: resources!.selectedRef === resource.ref, current: resources!.selectedRef === resource.ref ? "page" : undefined, disabled: resource.enabled === false, icon: resource.kind === "file" ? "▤" : "◇", className: "oc-project-tree__resource", dataAttributes: { "data-explorer-row": rowId, "data-resource-ref": resource.ref } });
      actions.set(rowId, () => resources!.onOpen(resource));
    }
  }

  return <section className="oc-project-directory" data-compact={compact || undefined} aria-label={label}>
    {showContext ? <><header><span>{label}</span><strong>{projects.length}</strong></header>
      <nav className="oc-project-path" aria-label="项目路径">
        <button type="button" aria-current={!selected || undefined} onClick={() => onSelect("")}>空间</button>
        {path.map((project, index) => <button type="button" key={project.slug} aria-current={index === path.length - 1 || undefined} onClick={() => onSelect(project.slug)}><span>/</span>{project.title}</button>)}
        {resources ? resourceParts.map((part, index) => <button type="button" key={`${part}:${index}`} aria-current={index === resourceParts.length - 1 && !resources.selectedRef || undefined} onClick={() => resources.onPath(resourceParts.slice(0, index + 1).join("/"))}><span>/</span>{part}</button>) : null}
      </nav></> : null}
    <div className="oc-project-tree">
      <AccessibleTree rows={treeRows} label={label} onSelect={(id) => actions.get(id)?.()} onToggle={(id, expanded) => { if (id.startsWith("project:")) setExpanded(id, expanded); else if (expanded) actions.get(id)?.(); }} />
      {resources?.pending ? <p className="oc-project-tree__state">正在读取内容…</p> : resources?.error ? <p className="oc-project-tree__state" role="alert">{resources.error}</p> : null}
      {!rows.length ? <p>当前范围没有匹配的项目。</p> : null}
    </div>
  </section>;
}

function selectedHref(slug: string, route: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "projects", obj: `project:${slug}` });
  for (const key of ["tag", "dim", "group", "q"] as const) {
    const value = route.params[key];
    if (value) params.set(key, value);
  }
  if (route.params.ptab === "content" || route.params.ptab === "work") params.set("ptab", route.params.ptab);
  return `/cockpit?${params.toString()}`;
}

export function ProjectWorkspace({ projects, selected, route, onNavigate, children }: {
  readonly projects: readonly ProjectCard[];
  readonly selected: string;
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
  readonly children: ReactNode;
}) {
  const desktop = getWorkspacePresentation() === "desktop";
  const [localOpen, setLocalOpen] = useState(false);
  const [overlay, setOverlay] = useState(false);
  const expandedNodes = useWorkspaceUi((state) => state.expandedNodeIds);
  const setNodeExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const open = desktop ? expandedNodes.has(DESKTOP_PROJECT_DIRECTORY_NODE) : localOpen;
  const setOpen = useCallback((value: boolean) => {
    if (desktop) setNodeExpanded(DESKTOP_PROJECT_DIRECTORY_NODE, value);
    else setLocalOpen(value);
  }, [desktop, setNodeExpanded]);
  const [query, setQuery] = useState("");
  const trigger = useRef<HTMLButtonElement>(null);
  const workspace = useRef<HTMLDivElement>(null);
  const primary = useRef<HTMLElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const dismiss = useCallback(() => {
    setOpen(false);
    window.requestAnimationFrame(() => {
      const target = desktop ? document.querySelector<HTMLButtonElement>("[data-desktop-project-directory-trigger]") : trigger.current;
      target?.focus({ preventScroll: true });
    });
  }, [desktop, setOpen]);
  useLayoutEffect(() => {
    const root = workspace.current;
    if (!desktop || !root) return;
    let compact = root.getBoundingClientRect().width <= 960;
    setOverlay(compact);
    setOpen(!selected && !compact);
    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return;
      const next = entry.contentRect.width <= 960;
      if (next === compact) return;
      compact = next;
      setOverlay(next);
      if (next) setOpen(false);
    });
    observer.observe(root);
    return () => observer.disconnect();
  }, [desktop, selected, setOpen]);
  useEffect(() => {
    const restore = (event?: Event) => {
      let pending: string | null = null;
      try { pending = window.sessionStorage.getItem("oc.floorplan.return-focus"); } catch { /* URL navigation still works without storage. */ }
      const requested = event instanceof CustomEvent && typeof event.detail?.key === "string" ? event.detail.key : pending;
      if (!requested) return;
      const target = workspace.current?.querySelector<HTMLElement>(`[data-restoration-key="${CSS.escape(requested)}"]`);
      target?.focus({ preventScroll: true });
      if (target && requested === pending) {
        try { window.sessionStorage.removeItem("oc.floorplan.return-focus"); } catch { /* Storage is optional. */ }
      }
    };
    restore(); window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [projects]);
  useEffect(() => {
    if (!open) return;
    if (desktop) {
      if (!overlay) return;
      const panel = dialog.current;
      panel?.showModal();
      panel?.querySelector<HTMLInputElement>("input")?.focus();
      return () => panel?.close();
    }
    const panel = document.getElementById("project-directory-panel");
    panel?.querySelector<HTMLElement>("input, button")?.focus();
    const keyboard = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); dismiss(); return; }
      if (event.key !== "Tab" || !panel) return;
      const focusable = [...panel.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled])")];
      const first = focusable[0]; const last = focusable.at(-1);
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", keyboard); return () => document.removeEventListener("keydown", keyboard);
  }, [open, desktop, overlay, dismiss]);
  const onSelect = (slug: string) => {
    onNavigate(slug ? selectedHref(slug, route) : "/cockpit?v=map&kind=projects");
    setOpen(false);
    if (desktop) window.requestAnimationFrame(() => primary.current?.focus({ preventScroll: true }));
  };
  const contents = <div className="oc-project-directory-content">
      <header><button type="button" onClick={() => onSelect("")}><span>PROJECTS</span><strong>项目目录</strong></button><button type="button" aria-label="关闭项目目录" onClick={dismiss}>×</button></header>
      <label className="oc-project-tree-search"><span>查找项目</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称、路径、类型或标签" /></label>
      <ProjectDirectory projects={projects} selected={selected} query={query} showContext={false} onSelect={onSelect} />
    </div>;
  return <div ref={workspace} className="oc-project-workspace" data-desktop-directory={desktop || undefined} data-directory-open={desktop ? open : undefined} data-directory-overlay={desktop ? overlay : undefined}>
    {!desktop ? <button ref={trigger} type="button" className="oc-project-directory-trigger" aria-expanded={open} aria-controls="project-directory-panel" onClick={() => setOpen(!open)}>项目目录</button> : null}
    {!desktop && open ? <button type="button" className="oc-project-directory-scrim" aria-label="关闭项目目录" onClick={dismiss} /> : null}
    {desktop && overlay ? <dialog ref={dialog} id="project-directory-panel" className="oc-project-rail" aria-label="项目目录" onCancel={(event) => { event.preventDefault(); dismiss(); }} onClick={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
      {contents}
    </dialog> : <aside id="project-directory-panel" className="oc-project-rail" data-open={open || undefined} hidden={desktop && !open} role={!desktop && open ? "dialog" : undefined} aria-modal={!desktop && open || undefined} aria-label="项目目录">
      {contents}
    </aside>}
    <main ref={primary} className="oc-project-main" tabIndex={-1} aria-label="项目工作面">{children}</main>
  </div>;
}
