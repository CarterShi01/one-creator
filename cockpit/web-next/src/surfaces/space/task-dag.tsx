import type { TaskDagPage } from "@oc/contract/task";

export function TaskDagCanvas({ graph, onSelect }: { readonly graph: TaskDagPage; readonly onSelect: (id: string) => void }) {
  const levels = new Map<number, typeof graph.cards>();
  for (const card of graph.cards) { const depth = card.depth ?? 0; levels.set(depth, [...(levels.get(depth) ?? []), card]); }
  return <div className="oc-m5-dag-canvas" role="group" aria-label={`任务 DAG，母 Task ${graph.root_id}，共 ${graph.cards.length} 个节点`}>
    {[...levels.entries()].sort(([a], [b]) => a - b).map(([depth, cards]) => <section key={depth}><header><span>{depth === 0 ? "起点" : `第 ${depth} 层`}</span><small>{cards.length} 个 Task</small></header><div>{cards.map((card) => { const parents = graph.links.filter((link) => link.child === card.id).map((link) => `#${link.parent}`); return <button type="button" key={card.id} data-status={card.status} aria-current={card.id === graph.selected_id || undefined} onClick={() => onSelect(card.id)}><span>{statusLabel(card.status)}</span><strong>{card.title}</strong><small>Task #{card.id}{parents.length ? ` · 来自 ${parents.join(", ")}` : " · 母 Task"}</small></button>; })}</div></section>)}
  </div>;
}

function statusLabel(status: string): string { return ({ todo: "待办", ready: "可开始", running: "进行中", blocked: "受阻", done: "已完成" } as Record<string, string>)[status] ?? status; }
