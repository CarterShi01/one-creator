import { Fragment, useEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import { buildProjectTree, filterProjectTree, projectBreadcrumb, type ProjectTreeNode, type RouteSnapshot } from "@cockpit/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectDocumentEntry } from "@oc/contract/project-documents";
import { useWorkspaceUi } from "@/state";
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
    (project) => `${project.title} ${project.slug} ${project.description ?? ""} ${project.tags.join(" ")}`), [query, tree.roots]);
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

  const focusRow = (event: KeyboardEvent<HTMLDivElement>, offset: number | "first" | "last") => {
    const elements = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("button[data-explorer-row]")];
    const current = elements.indexOf((event.target as HTMLElement).closest<HTMLButtonElement>("button[data-explorer-row]")!);
    const next = offset === "first" ? 0 : offset === "last" ? elements.length - 1 : Math.max(0, Math.min(elements.length - 1, current + offset));
    elements[next]?.focus();
  };
  const keyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const row = (event.target as HTMLElement).closest<HTMLButtonElement>("button[data-explorer-row]");
    if (!row) return;
    const slug = row.dataset.projectRow;
    const entry = rows.find(({ node }) => node.project.slug === slug);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault(); focusRow(event, event.key === "ArrowDown" ? 1 : -1);
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault(); focusRow(event, event.key === "Home" ? "first" : "last");
    } else if (event.key === "ArrowRight" && entry?.node.children.length) {
      event.preventDefault();
      if (!entry.expanded) setExpanded(`project:${slug}`, true); else focusRow(event, 1);
    } else if (event.key === "ArrowRight" && row.dataset.resourceRef) {
      const resource = resources?.entries.find((item) => item.ref === row.dataset.resourceRef);
      if (resource && resource.kind !== "file") { event.preventDefault(); resources?.onOpen(resource); }
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (entry?.expanded && entry.node.children.length) setExpanded(`project:${slug}`, false);
      else if (entry?.node.project.parent) event.currentTarget.querySelector<HTMLButtonElement>(`button[data-project-row="${CSS.escape(entry.node.project.parent)}"]`)?.focus();
      else if (!slug && resources) {
        const currentPath = row.dataset.resourcePath ?? resources.path;
        const parent = currentPath.includes("/") ? currentPath.slice(0, currentPath.lastIndexOf("/")) : "";
        const target = currentPath
          ? event.currentTarget.querySelector<HTMLButtonElement>(`button[data-resource-path="${CSS.escape(parent)}"]`)
          : null;
        (target ?? event.currentTarget.querySelector<HTMLButtonElement>(`button[data-project-row="${CSS.escape(resources.project)}"]`))?.focus();
      }
    }
  };

  const resourceParts = resources?.path.split("/").filter(Boolean) ?? [];
  const resourceDepth = (rows.find(({ node }) => node.project.slug === resources?.project)?.node.depth ?? 0) + 1;

  return <section className="oc-project-directory" data-compact={compact || undefined} aria-label={label}>
    {showContext ? <><header><span>{label}</span><strong>{projects.length}</strong></header>
      <nav className="oc-project-path" aria-label="项目路径">
        <button type="button" aria-current={!selected || undefined} onClick={() => onSelect("")}>空间</button>
        {path.map((project, index) => <button type="button" key={project.slug} aria-current={index === path.length - 1 || undefined} onClick={() => onSelect(project.slug)}><span>/</span>{project.title}</button>)}
        {resources ? resourceParts.map((part, index) => <button type="button" key={`${part}:${index}`} aria-current={index === resourceParts.length - 1 && !resources.selectedRef || undefined} onClick={() => resources.onPath(resourceParts.slice(0, index + 1).join("/"))}><span>/</span>{part}</button>) : null}
      </nav></> : null}
    <div className="oc-project-tree" role="tree" aria-label={label} onKeyDown={keyDown}>
      {includeAll ? <button type="button" className="oc-project-tree__all" data-explorer-row="all" data-project-row="" role="treeitem" aria-current={!selected || undefined} onClick={() => onSelect("")}><span aria-hidden>⌂</span><strong>全部项目</strong><small>聚合工作</small></button> : null}
      {rows.map(({ node, expanded }) => {
        const key = `project:${node.project.slug}`;
        const hasResourceChildren = resources?.project === node.project.slug;
        const hasChildren = node.children.length > 0 || hasResourceChildren;
        return <Fragment key={node.project.slug}><button type="button" className="oc-project-tree__row" style={{ "--tree-indent": `${node.depth * 18}px` } as CSSProperties} data-explorer-row={`project:${node.project.slug}`} data-project-row={node.project.slug} role="treeitem" aria-level={node.depth + 1} aria-expanded={hasChildren ? expanded || hasResourceChildren : undefined} aria-current={selected === node.project.slug && !resources?.selectedRef ? "page" : undefined} data-restoration-key={`project:${node.project.slug}`} onClick={(event) => { if (hasChildren && (event.target as HTMLElement).closest(".oc-project-tree__glyph")) { setExpanded(key, !expanded); return; } if (hasChildren) setExpanded(key, true); onSelect(node.project.slug); }}>
          <span className="oc-project-tree__glyph" aria-hidden>{hasChildren ? expanded || hasResourceChildren ? "⌄" : "›" : "□"}</span><strong>{node.project.title}</strong><small>{node.project.slug}</small>
          {(node.detached || node.cyclic) ? <em title={node.cyclic ? "项目父链存在循环" : "上级项目当前不可见"}>!</em> : node.project.status !== "active" ? <em>{node.project.status}</em> : node.project.tags.includes("goal") ? <em>目标</em> : node.project.tags.includes("area") ? <em>领域</em> : null}
        </button>{hasResourceChildren ? <>
          {resourceParts.map((part, index) => { const resourcePath = resourceParts.slice(0, index + 1).join("/"); return <button type="button" className="oc-project-tree__resource" key={`path:${resourcePath}`} style={{ "--tree-indent": `${(resourceDepth + index) * 18}px` } as CSSProperties} data-explorer-row={`path:${resourcePath}`} data-resource-path={resourcePath} role="treeitem" aria-level={resourceDepth + index + 1} aria-expanded="true" aria-current={!resources!.selectedRef && index === resourceParts.length - 1 || undefined} onClick={() => resources!.onPath(resourcePath)}><span aria-hidden>⌄</span><strong>{part}</strong><small>目录</small></button>; })}
          {resources!.pending ? <p className="oc-project-tree__state">正在读取内容…</p> : resources!.error ? <p className="oc-project-tree__state" role="alert">{resources!.error}</p> : resources!.entries.map((resource) => <button type="button" className="oc-project-tree__resource" key={resource.ref} style={{ "--tree-indent": `${(resourceDepth + resourceParts.length) * 18}px` } as CSSProperties} data-explorer-row={`resource:${resource.ref}`} data-resource-ref={resource.ref} role="treeitem" aria-level={resourceDepth + resourceParts.length + 1} aria-expanded={resource.kind === "file" ? undefined : false} aria-current={resources!.selectedRef === resource.ref || undefined} disabled={resource.enabled === false} onClick={() => resources!.onOpen(resource)}><span aria-hidden>{resource.kind === "file" ? "▤" : "›"}</span><strong>{resource.name}</strong><small>{resource.enabled === false ? "未启用" : resource.kind === "file" ? "页面" : "目录"}</small></button>)}
        </> : null}</Fragment>;
      })}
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
  return `/?${params.toString()}`;
}

export function ProjectWorkspace({ projects, selected, route, onNavigate, children }: {
  readonly projects: readonly ProjectCard[];
  readonly selected: string;
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
  readonly children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const trigger = useRef<HTMLButtonElement>(null);
  const workspace = useRef<HTMLDivElement>(null);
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
    const panel = document.getElementById("project-directory-panel");
    panel?.querySelector<HTMLElement>("input, button")?.focus();
    const keyboard = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); setOpen(false); trigger.current?.focus(); return; }
      if (event.key !== "Tab" || !panel) return;
      const focusable = [...panel.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled])")];
      const first = focusable[0]; const last = focusable.at(-1);
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", keyboard); return () => document.removeEventListener("keydown", keyboard);
  }, [open]);
  const onSelect = (slug: string) => { onNavigate(slug ? selectedHref(slug, route) : "/?v=map&kind=projects"); setOpen(false); };
  return <div ref={workspace} className="oc-project-workspace">
    <button ref={trigger} type="button" className="oc-project-directory-trigger" aria-expanded={open} aria-controls="project-directory-panel" onClick={() => setOpen((value) => !value)}>项目目录</button>
    {open ? <button type="button" className="oc-project-directory-scrim" aria-label="关闭项目目录" onClick={() => setOpen(false)} /> : null}
    <aside id="project-directory-panel" className="oc-project-rail" data-open={open || undefined} role={open ? "dialog" : undefined} aria-modal={open || undefined} aria-label={open ? "项目目录" : undefined}>
      <header><button type="button" onClick={() => onSelect("")}><span>PROJECTS</span><strong>项目目录</strong></button><button type="button" aria-label="关闭项目目录" onClick={() => setOpen(false)}>×</button></header>
      <label className="oc-project-tree-search"><span>查找项目</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称、路径或标签" /></label>
      <ProjectDirectory projects={projects} selected={selected} query={query} showContext={false} onSelect={onSelect} />
    </aside>
    <main className="oc-project-main">{children}</main>
  </div>;
}
