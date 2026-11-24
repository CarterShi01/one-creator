import { useEffect, useMemo, useRef, useState } from "react";
import type { Core, ElementDefinition, LayoutOptions } from "cytoscape";
import type { StylesheetJson } from "cytoscape";
import { TASK_STATUS_LABEL, type TaskDagPage } from "@oc/contract/task";
import { observeTheme } from "@/design/appearance";

function statusLabel(status: string): string {
  return (TASK_STATUS_LABEL as Readonly<Record<string, string>>)[status] ?? status;
}
/** The graph draws on a canvas, so it reads the palette from CSS once per palette. */
function dagStyle(): StylesheetJson {
  const css = getComputedStyle(document.documentElement);
  const token = (name: string) => css.getPropertyValue(`--oc-color-${name}`).trim();
  const font = css.getPropertyValue("--oc-font-body").trim() || "sans-serif";
  return [
    { selector: "node", style: { "background-color": token("instrument"), "border-color": token("line-strong"), "border-width": 1, color: token("graphite"), label: "data(label)", "font-family": font, "font-size": 11, "font-weight": 600, "text-valign": "center", "text-halign": "center", "text-wrap": "wrap", "text-max-width": "150px", shape: "round-rectangle", width: 164, height: 56, padding: "7px" } },
    { selector: 'node[root = "yes"]', style: { "background-color": token("trace-soft"), "border-color": token("trace"), "border-width": 2 } },
    { selector: 'node[status = "ready"]', style: { "border-color": token("success") } },
    { selector: 'node[status = "running"]', style: { "border-color": token("trace") } },
    { selector: 'node[status = "blocked"]', style: { "background-color": token("attention-soft"), "border-color": token("attention") } },
    { selector: 'node[status = "done"]', style: { "background-color": token("chip"), "border-color": token("line-strong"), color: token("steel") } },
    { selector: "edge", style: { width: 1.4, "line-color": token("line-strong"), "target-arrow-color": token("line-strong"), "target-arrow-shape": "triangle", "curve-style": "taxi", "taxi-direction": "rightward" } },
    { selector: ":selected", style: { "border-width": 3, "border-color": token("trace"), "overlay-opacity": 0 } },
  ] as StylesheetJson;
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
    let stopTheme: (() => void) | null = null;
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
        style: dagStyle(),
      });
      graphRef.current = runtime;
      stopTheme = observeTheme(() => runtime.style(dagStyle()));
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
      stopTheme?.();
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
      <div ref={host} className="oc-m5-dag-graph" role="img" aria-label={`任务 DAG，根 Task ${graph.root_id}，共 ${graph.cards.length} 个节点`} />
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
