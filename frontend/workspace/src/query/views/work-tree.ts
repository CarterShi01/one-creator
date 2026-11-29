/**
 * The left tree beside an opened Task (resource-experience spec 7.4).
 *
 *   项目 → 一件完整工作 (the root Task) → the Tasks that must be done first
 *
 * Dependencies form a graph and a tree is one fixed reading of it. A root is
 * the Task nothing waits on (`dag.role === "root"`); under any Task come the
 * Tasks it depends on. When a Task is a prerequisite of several Tasks in the
 * same family it is drawn once, under the one nearest the root (the smaller
 * Task id on a tie), and says which other Tasks also wait for it. A Task that
 * belongs to several roots (`shared`) appears once under each, marked 共用.
 * Siblings are ordered by Task id, so the tree reads the same every time.
 */
import type { ProjectTask, TaskDagPage } from "@oc/contract/task";

export type WorkTreeRowKind = "project" | "root" | "task" | "loose";

export interface WorkTreeRow {
  /** Unique per row: one Task may appear under several roots. */
  readonly id: string;
  readonly kind: WorkTreeRowKind;
  readonly depth: number;
  readonly label: string;
  /** The Task this row opens; empty on a project row. */
  readonly taskId: string;
  /** Project slug ("" for 无项目) on every row. */
  readonly project: string;
  readonly expandable: boolean;
  readonly expanded: boolean;
  readonly status?: ProjectTask["status"];
  /** Other Tasks that also wait for this one (besides its parent in the tree). */
  readonly alsoBefore: readonly { readonly id: string; readonly title: string }[];
  readonly shared: boolean;
}

const byId = (a: string, b: string): number => {
  const x = Number(a), y = Number(b);
  return Number.isFinite(x) && Number.isFinite(y) ? x - y : a < b ? -1 : a > b ? 1 : 0;
};

/** Project rows are `project:<slug>`; root rows `root:<id>`; Task rows `task:<root>:<id>`. */
export function projectRowId(project: string): string { return `project:${project}`; }
export function rootRowId(root: string): string { return `root:${root}`; }

interface Family {
  readonly cards: ReadonlyMap<string, ProjectTask>;
  /** Task id -> the Tasks it depends on (its children in the tree). */
  readonly upstream: ReadonlyMap<string, readonly string[]>;
  /** Task id -> the Tasks that wait for it. */
  readonly downstream: ReadonlyMap<string, readonly string[]>;
}

function familyFrom(root: string, dag: TaskDagPage | undefined, loaded: readonly ProjectTask[]): Family {
  const cards = new Map<string, ProjectTask>();
  const upstream = new Map<string, string[]>();
  const downstream = new Map<string, string[]>();
  const link = (parent: string, child: string) => {
    // `links` read parent -> child: the parent must be done before the child.
    if (!upstream.has(child)) upstream.set(child, []);
    if (!upstream.get(child)!.includes(parent)) upstream.get(child)!.push(parent);
    if (!downstream.has(parent)) downstream.set(parent, []);
    if (!downstream.get(parent)!.includes(child)) downstream.get(parent)!.push(child);
  };
  if (dag && dag.root_id === root) {
    for (const card of dag.cards) cards.set(card.id, card);
    for (const item of dag.links) link(item.parent, item.child);
  } else {
    // Without the family's own read, only what the board has loaded of it.
    for (const task of loaded) if (task.id === root || task.dag.root_ids.includes(root)) cards.set(task.id, task);
    for (const task of cards.values()) for (const dependency of task.dependencies) if (cards.has(dependency)) link(dependency, task.id);
  }
  return { cards, upstream, downstream };
}

/** Each Task's parent in the tree: breadth first from the root, nearest wins, smaller id on a tie. */
function treeParents(root: string, family: Family): ReadonlyMap<string, string> {
  const parent = new Map<string, string>();
  const seen = new Set([root]);
  let level = [root];
  while (level.length) {
    const next: string[] = [];
    for (const node of [...level].sort(byId)) {
      for (const child of [...(family.upstream.get(node) ?? [])].sort(byId)) {
        if (seen.has(child) || !family.cards.has(child)) continue;
        seen.add(child);
        parent.set(child, node);
        next.push(child);
      }
    }
    level = next;
  }
  return parent;
}

export interface WorkTreeInput {
  /** Every Task the board has loaded. */
  readonly tasks: readonly ProjectTask[];
  /** Families read in full, by root id (the opened Task's at least). */
  readonly families: ReadonlyMap<string, TaskDagPage>;
  /** The opened Task. */
  readonly selected: string;
  /** Row ids the person expanded or collapsed; others follow the default. */
  readonly toggled: ReadonlyMap<string, boolean>;
  /** Shown titles of projects by slug. */
  readonly projectTitles?: ReadonlyMap<string, string>;
}

/** The visible rows, top to bottom. */
export function buildWorkTree(input: WorkTreeInput): readonly WorkTreeRow[] {
  const all = new Map<string, ProjectTask>();
  for (const task of input.tasks) all.set(task.id, task);
  for (const dag of input.families.values()) for (const card of dag.cards) if (!all.has(card.id)) all.set(card.id, card);
  const selected = all.get(input.selected);
  const selectedRoots = new Set(selected ? selected.dag.root_ids.length ? selected.dag.root_ids : [selected.id] : []);

  const projects = new Map<string, ProjectTask[]>();
  for (const task of all.values()) {
    const key = task.project ?? "";
    if (!projects.has(key)) projects.set(key, []);
    projects.get(key)!.push(task);
  }
  const projectOrder = [...projects.keys()].sort((a, b) =>
    Number(b === (selected?.project ?? "")) - Number(a === (selected?.project ?? "")) || Number(a === "") - Number(b === "")
    || (input.projectTitles?.get(a) ?? a).localeCompare(input.projectTitles?.get(b) ?? b, "zh-CN"));

  const open = (id: string, fallback: boolean) => input.toggled.get(id) ?? fallback;
  const rows: WorkTreeRow[] = [];
  for (const project of projectOrder) {
    const tasks = projects.get(project)!;
    const projectId = projectRowId(project);
    const projectOpen = open(projectId, project === (selected?.project ?? "") || projectOrder.length === 1);
    rows.push({ id: projectId, kind: "project", depth: 0, label: project ? input.projectTitles?.get(project) ?? project : "无项目",
      taskId: "", project, expandable: true, expanded: projectOpen, alsoBefore: [], shared: false });
    if (!projectOpen) continue;
    const roots = tasks.filter((task) => task.dag.role === "root").map((task) => task.id);
    for (const root of selectedRoots) if (all.get(root)?.project === (project || null) && !roots.includes(root)) roots.push(root);
    const rootSet = new Set(roots);
    // A Task whose root is not loaded here (or that has none) is listed on its own.
    const loose = tasks.filter((task) => !rootSet.has(task.id)
      && !task.dag.root_ids.some((root) => rootSet.has(root))).map((task) => task.id);
    for (const root of [...roots].sort(byId)) {
      const card = all.get(root)!;
      const family = familyFrom(root, input.families.get(root), [...all.values()]);
      const parents = new Map(treeParents(root, family));
      // Membership, unlike prerequisites, includes steps with no handoff edge.
      for (const card of family.cards.values()) {
        if (card.id !== root && card.dag.root_id === root && !parents.has(card.id)) {
          parents.set(card.id, root);
        }
      }
      const children = new Map<string, string[]>();
      for (const [child, parent] of parents) {
        if (!children.has(parent)) children.set(parent, []);
        children.get(parent)!.push(child);
      }
      const rootId = rootRowId(root);
      const hasChildren = (children.get(root)?.length ?? 0) > 0;
      const rootOpen = open(rootId, selectedRoots.has(root));
      rows.push({ id: rootId, kind: "root", depth: 1, label: card.title, taskId: root, project, expandable: hasChildren || !input.families.has(root),
        expanded: rootOpen, status: card.status, alsoBefore: [], shared: false });
      if (!rootOpen) continue;
      const visit = (node: string, depth: number) => {
        for (const child of [...(children.get(node) ?? [])].sort(byId)) {
          const task = family.cards.get(child)!;
          const rowId = `task:${root}:${child}`;
          const grand = (children.get(child)?.length ?? 0) > 0;
          const childOpen = open(rowId, true);
          const also = (family.downstream.get(child) ?? []).filter((id) => id !== node && family.cards.has(id)).sort(byId)
            .map((id) => ({ id, title: family.cards.get(id)!.title }));
          rows.push({ id: rowId, kind: "task", depth, label: task.title, taskId: child, project, expandable: grand, expanded: grand && childOpen,
            status: task.status, alsoBefore: also, shared: task.dag.role === "shared" });
          if (grand && childOpen) visit(child, depth + 1);
        }
      };
      visit(root, 2);
    }
    for (const id of loose.sort(byId)) {
      const task = all.get(id)!;
      rows.push({ id: `loose:${id}`, kind: "loose", depth: 1, label: task.title, taskId: id, project, expandable: false, expanded: false,
        status: task.status, alsoBefore: [], shared: task.dag.role === "shared" });
    }
  }
  return rows;
}
