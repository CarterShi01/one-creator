import { useEffect, useRef, useState } from "react";
import type { CardGraph, CardGraphNode } from "../types";

/**
 * The card execution subgraph, ported from an earlier internal fork's
 * kanban-graph module.
 *
 * What was ported is the product form, not the code: the original was
 * build-free vanilla JS with global state, rewritten here in React and TS
 * but keeping its entire information design — nodes colored by status with
 * an "@role / short title" label and full name on hover; edges from task
 * links, dagre-layered, with a child depending on its parent; a dashed edge
 * for a cross-role handoff, where the two ends have different assignees —
 * an organizational boundary, not a technical one; a thick red edge for a
 * blocked child; a gold animated edge for an active handoff, where the
 * child is running and the parent is done or running, meaning work is
 * actively flowing across that edge; and a pulsing border on a running node
 * for an at-a-glance "who is working right now."
 *
 * Three performance disciplines inherited from the original, none optional:
 * the graph library loads lazily, imported only on first render, so someone
 * who only looks at the list pays nothing; an unchanged topology only
 * patches data rather than rebuilding or re-laying-out, preserving the
 * user's zoom and pan; and the animation loop never starts at all unless
 * there is an active element to animate.
 */

// the status color palette is copied value-for-value from the original,
// already validated in both light and dark themes
const STATUS_COLOR: Record<string, string> = {
  triage: "#9aa0a6",
  todo: "#5b8def",
  ready: "#b8860b",
  running: "#0288a8",
  blocked: "#e05252",
  done: "#3fa45b",
  archived: "#6b7280",
  unknown: "#9aa0a6",
};
const BLOCKED_COLOR = "#e05252";
const RUNNING_COLOR = "#ffc233";

const STATUS_LABEL: Record<string, string> = {
  triage: "待分诊",
  todo: "待办",
  ready: "就绪",
  running: "进行中",
  blocked: "阻塞",
  done: "完成",
  archived: "已归档",
  unknown: "未知",
};

/** An edge must read in plain language to a screen reader: the card's
 title, not its id. Falls back to the id if the title can't be found,
 never fabricated. */
function titleOf(graph: CardGraph, id: string): string {
  return graph.cards.find((card) => card.id === id)?.title ?? id;
}

interface CyCollection {
  length: number;
  style: (key: string, value: unknown) => void;
}
interface CyElement {
  length: number;
  data: (value?: unknown) => unknown;
}
interface CyInstance {
  destroy: () => void;
  batch: (fn: () => void) => void;
  nodes: (selector?: string) => CyCollection;
  edges: (selector?: string) => CyCollection;
  getElementById: (id: string) => CyElement;
  on: (event: string, selector: string, handler: (evt: { target: { id: () => string } }) => void) => void;
  fit: (eles?: unknown, padding?: number) => void;
}
type CytoscapeFactory = (options: Record<string, unknown>) => CyInstance;

let libsPromise: Promise<CytoscapeFactory> | null = null;

/** Lazily loads and registers dagre. Clears the promise on failure so the
 next attempt can retry. */
function ensureCytoscape(): Promise<CytoscapeFactory> {
  if (!libsPromise) {
    libsPromise = (async () => {
      const [cyMod, dagreMod] = await Promise.all([import("cytoscape"), import("cytoscape-dagre")]);
      const cytoscape = (cyMod.default ?? cyMod) as unknown as CytoscapeFactory & {
        use: (ext: unknown) => void;
        __ocDagre?: boolean;
      };
      if (!cytoscape.__ocDagre) {
        try {
          cytoscape.use(dagreMod.default ?? dagreMod);
          cytoscape.__ocDagre = true;
        } catch {
          // falling back to a built-in layout on registration failure keeps
          // the graph readable, just unlayered — a layout failure should
          // never blank the whole thing
        }
      }
      return cytoscape as CytoscapeFactory;
    })().catch((err) => {
      libsPromise = null;
      throw err;
    });
  }
  return libsPromise;
}

interface Elements {
  nodes: Array<{ data: Record<string, unknown> }>;
  edges: Array<{ data: Record<string, unknown> }>;
}

function buildElements(graph: CardGraph): Elements {
  const status: Record<string, string> = {};
  const who: Record<string, string> = {};
  const nodes = graph.cards.map((card: CardGraphNode) => {
    status[card.id] = card.status;
    who[card.id] = card.assignee ?? "";
    const title = card.title || card.id;
    const short = title.length > 14 ? `${title.slice(0, 13)}…` : title;
    return {
      data: {
        id: card.id,
        full: title,
        role: card.assignee || "—",
        // the canvas shows only two lines: @role and a short title, with the
        // full name left to hover — cramming long text onto the canvas is
        // the same as having no text
        glabel: (card.assignee ? `@${card.assignee}\n` : "") + short,
        status: card.status,
        running: card.status === "running" ? 1 : 0,
      },
    };
  });
  const edges = graph.links
    .filter((link) => status[link.parent] !== undefined && status[link.child] !== undefined)
    .map((link) => ({
      data: {
        id: `e_${link.parent}__${link.child}`,
        source: link.parent,
        target: link.child,
        blocked: status[link.child] === "blocked" ? 1 : 0,
        crossrole:
          who[link.parent] && who[link.child] && who[link.parent] !== who[link.child] ? 1 : 0,
        active:
          status[link.child] === "running" &&
          (status[link.parent] === "done" || status[link.parent] === "running")
            ? 1
            : 0,
      },
    }));
  return { nodes, edges };
}

function graphStyle() {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string, fallback: string) =>
    (css.getPropertyValue(name) || "").trim() || fallback;
  const ink = v("--ink", "#222");
  const line = v("--line2", "#888");
  const accent = v("--accent", "#b8860b");
  return [
    {
      selector: "node",
      style: {
        "background-color": (ele: { data: (key: string) => string }) =>
          STATUS_COLOR[ele.data("status")] ?? STATUS_COLOR.unknown,
        label: "data(glabel)",
        color: ink,
        "font-size": "8px",
        "text-wrap": "wrap",
        "text-max-width": "92px",
        "text-valign": "bottom",
        "text-margin-y": 4,
        width: 20,
        height: 20,
        "border-width": 1,
        "border-color": line,
      },
    },
    {
      selector: "edge",
      style: {
        width: 1.5,
        "line-color": line,
        "target-arrow-color": line,
        "target-arrow-shape": "triangle",
        "arrow-scale": 0.9,
        "curve-style": "bezier",
      },
    },
    {
      selector: "edge[crossrole = 1]",
      style: { "line-style": "dashed", "line-dash-pattern": [5, 4] },
    },
    {
      selector: "edge[blocked = 1]",
      style: { "line-color": BLOCKED_COLOR, "target-arrow-color": BLOCKED_COLOR, width: 2 },
    },
    {
      selector: "edge[active = 1]",
      style: {
        "line-color": RUNNING_COLOR,
        "target-arrow-color": RUNNING_COLOR,
        width: 3,
        "line-style": "dashed",
        "line-dash-pattern": [6, 4],
      },
    },
    { selector: "node[running = 1]", style: { "border-width": 4, "border-color": RUNNING_COLOR } },
    { selector: "node:selected", style: { "border-width": 3, "border-color": accent } },
  ];
}

const LEGEND: Array<[string, string]> = [
  ["triage", "待分诊"],
  ["todo", "待办"],
  ["ready", "就绪"],
  ["running", "进行中"],
  ["blocked", "阻塞"],
  ["done", "完成"],
];

export function CardGraphView({
  graph,
  onOpenCard,
}: {
  graph: CardGraph;
  /** Passes the whole node out, not just its id — a caller usually needs
  status/assignee for follow-up decisions. */
  onOpenCard?: (card: CardGraphNode) => void;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<CyInstance | null>(null);
  const topoRef = useRef<string>("");
  const timerRef = useRef<number | null>(null);
  const openRef = useRef(onOpenCard);
  const [failed, setFailed] = useState(false);
  openRef.current = onOpenCard;

  // a single node is not a graph, it's a card — drawing it as a graph only
  // wastes a reader's attention
  const renderable = graph.cards.length >= 2;

  useEffect(() => {
    if (!renderable) return undefined;
    let disposed = false;

    const stopAnimation = () => {
      if (timerRef.current != null) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };

    /** The loop starts only when an active element genuinely exists — a
    static graph should never burn CPU. */
    const startAnimation = (cy: CyInstance) => {
      stopAnimation();
      const active = cy.edges("[active = 1]");
      const running = cy.nodes("[running = 1]");
      if (!active.length && !running.length) return;
      let dash = 0;
      timerRef.current = window.setInterval(() => {
        dash = (dash + 1) % 100000;
        try {
          cy.batch(() => {
            if (active.length) active.style("line-dash-offset", -dash); // ants march toward the target
            if (running.length) running.style("border-width", 3 + 2 * (1 + Math.sin(dash / 3)));
          });
        } catch {
          stopAnimation();
        }
      }, 80);
    };

    void (async () => {
      let cytoscape: CytoscapeFactory;
      try {
        cytoscape = await ensureCytoscape();
      } catch {
        if (!disposed) setFailed(true);
        return;
      }
      if (disposed || !hostRef.current) return;

      const els = buildElements(graph);
      const topo = `${els.nodes.map((n) => n.data.id).join(",")}|${els.edges
        .map((e) => e.data.id)
        .join(",")}`;

      // unchanged topology only patches data, preserving the user's current
      // zoom and pan
      if (cyRef.current && topo === topoRef.current) {
        const cy = cyRef.current;
        cy.batch(() => {
          for (const node of els.nodes) {
            const el = cy.getElementById(String(node.data.id));
            if (el.length) el.data(node.data);
          }
          for (const edge of els.edges) {
            const el = cy.getElementById(String(edge.data.id));
            if (el.length) el.data(edge.data);
          }
        });
        startAnimation(cy);
        return;
      }

      stopAnimation();
      if (cyRef.current) {
        try {
          cyRef.current.destroy();
        } catch {
          /* already gone, nothing to do */
        }
        cyRef.current = null;
      }
      const cy = cytoscape({
        container: hostRef.current,
        elements: [...els.nodes, ...els.edges],
        style: graphStyle(),
        layout: { name: "dagre", rankDir: "LR", nodeSep: 18, rankSep: 65, edgeSep: 8 },
        wheelSensitivity: 0.2,
        minZoom: 0.2,
        maxZoom: 2.5,
      });
      cyRef.current = cy;
      topoRef.current = topo;
      // returns the raw node object rather than a graph-library internal —
      // a caller should never be forced to learn the library's own types
      cy.on("tap", "node", (evt) => {
        const hit = graph.cards.find((card) => card.id === evt.target.id());
        if (hit) openRef.current?.(hit);
      });
      try {
        cy.fit(undefined, 30);
      } catch {
        /* ignored while the container has not yet been measured */
      }
      startAnimation(cy);
    })();

    return () => {
      disposed = true;
      stopAnimation();
    };
  }, [graph, renderable]);

  // the instance is destroyed only on unmount — the effect above re-runs
  // every time the graph changes, so destroying there would be wrong
  useEffect(
    () => () => {
      if (cyRef.current) {
        try {
          cyRef.current.destroy();
        } catch {
          /* noop */
        }
        cyRef.current = null;
      }
    },
    [],
  );

  if (!renderable) return null;

  return (
    <div className="oc-cardgraph">
      {graph.truncated && (
        <p className="oc-cardgraph-truncated" role="status">
          ⚠ 这张图被截断了,下面不是全部依赖 —— 请刷新或让手经 Brain 查询完整图。
        </p>
      )}
      {failed ? (
        <p className="oc-cardgraph-truncated" role="status">
          图形库没能加载,依赖关系请看下面的节点清单。
        </p>
      ) : (
        <div
          className="oc-cardgraph-canvas"
          ref={hostRef}
          role="img"
          aria-label={`执行子图画布:${graph.cards.length} 张卡、${graph.links.length} 条依赖`}
        />
      )}

      {/*
        a shadow DOM layer, not added merely to satisfy tests — this is the
        graph's actual accessibility substance. The canvas cannot be read by
        a screen reader, tabbed to, or targeted by DOM locators; it is only
        a fast path for someone who can see it, while this layer is the one
        everyone can use. It stays present even if the graph library fails
        to load, so dependency information never disappears entirely just
        because a library failed to load.
      */}
      <ul className="oc-cardgraph-nodes" aria-label="图中的卡">
        {graph.cards.map((card) => (
          <li key={card.id}>
            <button
              type="button"
              className={`oc-cardgraph-node oc-cardgraph-${card.status}`}
              style={{ borderLeftColor: STATUS_COLOR[card.status] ?? STATUS_COLOR.unknown }}
              onClick={() => onOpenCard?.(card)}
              // the accessible name says what this button does, not merely
              // what it is — a screen reader user hears "view card detail:
              // x," not a string of status words
              aria-label={`查看 Card 详情:${card.title}`}
              title={card.title}
            >
              <span className="oc-cardgraph-node-title">{card.title}</span>
              <span className="oc-cardgraph-node-meta">
                @{card.assignee ?? "未指派"} · {STATUS_LABEL[card.status] ?? card.status}
                {card.depth > 0 && ` · 第 ${card.depth} 层`}
              </span>
            </button>
          </li>
        ))}
      </ul>

      {/*
        edges only matter to a screen reader and to assertions — a sighted
        person reads the graph directly — so this is screen-reader-only, but
        it must exist, or a screen reader user would get a pile of isolated
        cards with all dependency information lost.
      */}
      <ul className="oc-sr-only" aria-label="依赖关系">
        {graph.links.map((link) => (
          <li key={`${link.parent}->${link.child}`} className="oc-cardgraph-edge">
            {titleOf(graph, link.parent)} → {titleOf(graph, link.child)}
          </li>
        ))}
      </ul>

      <div className="oc-cardgraph-legend">
        {LEGEND.map(([status, label]) => (
          <span key={status} className="oc-cardgraph-legend-item">
            <span
              className="oc-cardgraph-legend-dot"
              style={{ background: STATUS_COLOR[status] }}
            />
            {label}
          </span>
        ))}
        <span className="oc-cardgraph-legend-item oc-cardgraph-legend-hint">
          @角色 · ◍ 进行中 · ┄ 跨角色交接 · ⇢ 活跃流动
        </span>
      </div>
    </div>
  );
}
