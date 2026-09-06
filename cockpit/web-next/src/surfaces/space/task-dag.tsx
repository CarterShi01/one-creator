import { useEffect, useMemo, useRef, useState } from "react";
import type { Core, ElementDefinition, LayoutOptions } from "cytoscape";
import type { TaskDagPage } from "@oc/contract/task";

function statusLabel(status: string): string {
  return ({ todo: "待办", ready: "可开始", running: "进行中", blocked: "受阻", done: "已完成" } as Record<string, string>)[status] ?? status;
}
function fitGraph(runtime: Core): void {
  runtime.fit(undefined, 42);
  if (runtime.zoom() > 1.05) {
    runtime.zoom(1.05);
    runtime.center(runtime.elements());
  }
}

export function TaskDagCanvas({ graph, selectedId, onSelect }: {
  readonly graph: TaskDagPage;
  readonly selectedId: string;
  readonly onSelect: (id: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const graphRef = useRef<Core | null>(null);
  const selectRef = useRef(onSelect);
  const generation = useRef(0);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => { selectRef.current = onSelect; }, [onSelect]);
  const elements = useMemo<ElementDefinition[]>(() => [
    ...graph.cards.map((card) => ({ data: {
      id: card.id,
      label: `${card.title}\n#${card.id} · ${statusLabel(card.status)}`,
      status: card.status,
      root: card.id === graph.root_id ? "yes" : "no",
    } })),
    ...graph.links.map((link, index) => ({ data: {
      id: `${link.parent}->${link.child}:${index}`,
      source: link.parent,
      target: link.child,
    } })),
  ], [graph.cards, graph.links, graph.root_id]);
  const topology = useMemo(() => elements.map((element) => String(element.data.id)).sort().join("|"), [elements]);

  useEffect(() => {
    const token = ++generation.current;
    let resizeObserver: ResizeObserver | null = null;
    setState("loading");
    void Promise.all([import("cytoscape"), import("cytoscape-dagre")]).then(([cyModule, dagreModule]) => {
      if (token !== generation.current || !host.current) return;
      const cytoscape = cyModule.default;
      cytoscape.use(dagreModule.default as never);
      const runtime = cytoscape({
        container: host.current,
        elements,
        minZoom: .3,
        maxZoom: 2.2,
        layout: { name: "dagre", rankDir: "LR", nodeSep: 34, rankSep: 92, padding: 42 } as LayoutOptions,
        style: [
          { selector: "node", style: { "background-color": "#f8faf9", "border-color": "#82939b", "border-width": 1, color: "#17252c", label: "data(label)", "font-family": "Red Hat Mono", "font-size": 10, "font-weight": "bold", "text-valign": "center", "text-halign": "center", "text-wrap": "wrap", "text-max-width": "150px", shape: "round-rectangle", width: 164, height: 56, padding: "7px" } },
          { selector: 'node[root = "yes"]', style: { "background-color": "#e2f0f1", "border-color": "#0b6973", "border-width": 3 } },
          { selector: 'node[status = "ready"]', style: { "background-color": "#edf8f3", "border-color": "#4d8a73" } },
          { selector: 'node[status = "running"]', style: { "background-color": "#e7f1f5", "border-color": "#34738c" } },
          { selector: 'node[status = "blocked"]', style: { "background-color": "#fff2e8", "border-color": "#b75c32" } },
          { selector: 'node[status = "done"]', style: { "background-color": "#f2f4f3", "border-color": "#66777e", opacity: .72 } },
          { selector: "edge", style: { width: 1.4, "line-color": "#8ea0a8", "target-arrow-color": "#8ea0a8", "target-arrow-shape": "triangle", "curve-style": "taxi", "taxi-direction": "rightward" } },
          { selector: ":selected", style: { "border-width": 4, "border-color": "#0b6973", "overlay-opacity": 0 } },
        ],
      });
      graphRef.current = runtime;
      runtime.on("tap", "node", (event) => selectRef.current(String(event.target.id())));
      const chosen = runtime.getElementById(selectedId);
      if (chosen.length) chosen.select();
      fitGraph(runtime);
      resizeObserver = new ResizeObserver(() => runtime.resize());
      resizeObserver.observe(host.current);
      setState("ready");
    }).catch(() => { if (token === generation.current) setState("error"); });
    return () => {
      generation.current += 1;
      resizeObserver?.disconnect();
      graphRef.current?.destroy();
      graphRef.current = null;
    };
    // Rebuild only when topology changes; selection below preserves the viewport.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [topology]);

  useEffect(() => {
    const runtime = graphRef.current;
    if (!runtime) return;
    runtime.elements().unselect();
    const selected = runtime.getElementById(selectedId);
    if (selected.length) selected.select();
  }, [selectedId]);

  return <>
    <div className="oc-m5-dag-frame" data-state={state}>
      <div ref={host} className="oc-m5-dag-graph" role="img" aria-label={`任务 DAG，母 Task ${graph.root_id}，共 ${graph.cards.length} 个节点`} />
      <div className="oc-m5-dag-controls" aria-label="DAG 视图控制">
        <button type="button" onClick={() => { const runtime = graphRef.current; const node = runtime?.getElementById(selectedId); if (runtime && node?.length) runtime.animate({ center: { eles: node }, zoom: Math.max(runtime.zoom(), .9) }, { duration: 220 }); }}>定位当前</button>
        <button type="button" onClick={() => { const runtime = graphRef.current; if (runtime) fitGraph(runtime); }}>查看全图</button>
      </div>
      {state !== "ready" ? <p role={state === "error" ? "alert" : "status"}>{state === "error" ? "图形引擎未载入；下方节点索引仍可操作。" : "正在绘制任务依赖关系…"}</p> : null}
    </div>
    <details className="oc-m5-dag-index">
      <summary>键盘可用 Task 索引 · {graph.cards.length}</summary>
      <div>{graph.cards.map((card) => <button type="button" key={card.id} data-status={card.status} aria-current={card.id === selectedId || undefined} onClick={() => onSelect(card.id)}><strong>{card.title}</strong><small>Task #{card.id} · {statusLabel(card.status)}</small></button>)}</div>
    </details>
  </>;
}
