export interface ProjectTreeItem {
  readonly slug: string;
  readonly title: string;
  readonly parent?: string;
}

export interface ProjectTreeNode<T extends ProjectTreeItem = ProjectTreeItem> {
  readonly project: T;
  readonly children: readonly ProjectTreeNode<T>[];
  readonly depth: number;
  readonly detached: boolean;
  readonly cyclic: boolean;
}

export interface ProjectTree<T extends ProjectTreeItem = ProjectTreeItem> {
  readonly roots: readonly ProjectTreeNode<T>[];
  readonly bySlug: ReadonlyMap<string, T>;
  readonly duplicateSlugs: readonly string[];
}

function compareProjects(left: ProjectTreeItem, right: ProjectTreeItem): number {
  return left.title.localeCompare(right.title, "zh-CN") || left.slug.localeCompare(right.slug, "en");
}

/**
 * Builds the visible Project hierarchy without inventing permission inheritance.
 * A missing or cyclic parent makes the item a visible root, so authorized children
 * are never lost merely because their parent is outside the caller's read set.
 */
export function buildProjectTree<T extends ProjectTreeItem>(projects: readonly T[]): ProjectTree<T> {
  const bySlug = new Map<string, T>();
  const duplicates = new Set<string>();
  for (const project of projects) {
    if (bySlug.has(project.slug)) duplicates.add(project.slug);
    else bySlug.set(project.slug, project);
  }

  const childSlugs = new Map<string, string[]>();
  const rootSlugs: string[] = [];
  const cyclic = new Set<string>();
  const detached = new Set<string>();

  const hasCycle = (slug: string): boolean => {
    const seen = new Set<string>([slug]);
    let parent = bySlug.get(slug)?.parent;
    while (parent && bySlug.has(parent)) {
      if (seen.has(parent)) return true;
      seen.add(parent);
      parent = bySlug.get(parent)?.parent;
    }
    return false;
  };

  for (const project of bySlug.values()) {
    const parent = project.parent;
    if (!parent) {
      rootSlugs.push(project.slug);
    } else if (!bySlug.has(parent)) {
      detached.add(project.slug);
      rootSlugs.push(project.slug);
    } else if (hasCycle(project.slug)) {
      cyclic.add(project.slug);
      rootSlugs.push(project.slug);
    } else {
      childSlugs.set(parent, [...(childSlugs.get(parent) ?? []), project.slug]);
    }
  }

  const makeNode = (slug: string, depth: number): ProjectTreeNode<T> => {
    const project = bySlug.get(slug)!;
    const children = (childSlugs.get(slug) ?? [])
      .map((child) => makeNode(child, depth + 1))
      .sort((left, right) => compareProjects(left.project, right.project));
    return { project, children, depth, detached: detached.has(slug), cyclic: cyclic.has(slug) };
  };

  const roots = [...new Set(rootSlugs)]
    .map((slug) => makeNode(slug, 0))
    .sort((left, right) => compareProjects(left.project, right.project));
  return { roots, bySlug, duplicateSlugs: [...duplicates].sort() };
}

export function projectBreadcrumb<T extends ProjectTreeItem>(tree: ProjectTree<T>, slug: string): readonly T[] {
  const result: T[] = [];
  const seen = new Set<string>();
  let current = tree.bySlug.get(slug);
  while (current && !seen.has(current.slug)) {
    result.unshift(current);
    seen.add(current.slug);
    current = current.parent ? tree.bySlug.get(current.parent) : undefined;
  }
  return result;
}

/** Keeps matching Projects and their ancestors; descendants are not implied matches. */
export function filterProjectTree<T extends ProjectTreeItem>(
  nodes: readonly ProjectTreeNode<T>[],
  query: string,
  searchable: (project: T) => string = (project) => `${project.title} ${project.slug}`,
): readonly ProjectTreeNode<T>[] {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return nodes;
  const filter = (node: ProjectTreeNode<T>): ProjectTreeNode<T> | null => {
    const children = node.children.map(filter).filter((item): item is ProjectTreeNode<T> => item !== null);
    if (!searchable(node.project).toLocaleLowerCase().includes(needle) && children.length === 0) return null;
    return { ...node, children };
  };
  return nodes.map(filter).filter((item): item is ProjectTreeNode<T> => item !== null);
}
