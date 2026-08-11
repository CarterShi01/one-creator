import { useEffect, useRef, useState } from "react";
import type { CardGraph, CardGraphNode } from "../types";

/**
 * Card 执行子图 —— 移植自 hermes-webui fork 的 `static/kanban-graph.js`(自建，MIT 底座)。
 *
 * 照搬的是**产品形态**，不是代码:原版是无构建的 vanilla JS + 全局 `window.*`，
 * 这里用 React + TS 重写，但保留它全部的信息设计:
 *   · 节点按状态着色，标签为「@role / 短标题」，悬停出全称;
 *   · 边 = `task_links`(parent → child = child 依赖 parent)，dagre 分层;
 *   · **跨角色交接边**虚线(两端 assignee 不同 —— 这是组织边界，不是技术边界);
 *   · **阻塞边**红色加粗(child 是 blocked);
 *   · **活跃交接边**金色 + 行军蚂蚁(child 在跑、parent 已完成/在跑 = 活正流过这条边);
 *   · **running 节点脉冲边框** —— 一眼看出此刻是谁在干。
 *
 * 三条从原版继承的性能纪律(都不是可选的):
 *   ① **图库懒加载**:cytoscape + dagre 只在**首次渲染图**时才 import，
 *      只看列表的人一个字节都不付;
 *   ② **拓扑不变则增量更新**:只 patch data，不重建不重排 —— 保住缩放/平移;
 *   ③ **没有活跃元素就不开定时器**:没有 running/active 时动画循环根本不启动。
 */

// 状态色板逐值照搬原版(它在明暗两套皮肤下都验证过)。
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

/** 边在读屏里要说人话:用卡标题而不是 id。找不到就退回 id,不编。 */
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

/** 懒加载 + 注册 dagre。失败时清掉 promise，让下次进入可以重试。 */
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
          // 注册失败退回内置布局:图仍可读，只是不再分层。不因布局失败而整块空白。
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
        // 画布上只放两行:@角色 + 短标题。全称留给悬停 —— 画布上塞长文字等于没文字。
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
  /** 传出整个节点而不只是 id —— 调用方往往还需要 status/assignee 做后续判断。 */
  onOpenCard?: (card: CardGraphNode) => void;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<CyInstance | null>(null);
  const topoRef = useRef<string>("");
  const timerRef = useRef<number | null>(null);
  const openRef = useRef(onOpenCard);
  const [failed, setFailed] = useState(false);
  openRef.current = onOpenCard;

  // 单节点不是图，是一张卡 —— 画出来只是浪费读者的注意力。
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

    /** 只有真的存在活跃元素时才开循环 —— 静态图不该烧 CPU。 */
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
            if (active.length) active.style("line-dash-offset", -dash); // 蚂蚁朝 target 走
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

      // 拓扑没变 → 只 patch data，保住用户当前的缩放与平移位置。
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
          /* 已经没了就算了 */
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
      // 回传原始节点对象而非 cytoscape 内部结构:调用方不应该被迫认识图库的类型。
      cy.on("tap", "node", (evt) => {
        const hit = graph.cards.find((card) => card.id === evt.target.id());
        if (hit) openRef.current?.(hit);
      });
      try {
        cy.fit(undefined, 30);
      } catch {
        /* 容器尚未量出尺寸时忽略 */
      }
      startAnimation(cy);
    })();

    return () => {
      disposed = true;
      stopAnimation();
    };
  }, [graph, renderable]);

  // 只在卸载时销毁实例(上面的 effect 每次 graph 变都会跑，不能在那里销毁)。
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
        DOM 影子层 —— 不是为测试凑的,是这张图的**可访问性本体**。
        cytoscape 画在 <canvas> 上:屏幕阅读器读不到、键盘 tab 不到、也无法用 DOM 定位。
        canvas 只是给能看见的人的**快速通道**;下面这层才是所有人都能用的那份。
        图库加载失败时它也照常在,所以依赖关系永远不会因为一个 CDN 抖动而彻底消失。
      */}
      <ul className="oc-cardgraph-nodes" aria-label="图中的卡">
        {graph.cards.map((card) => (
          <li key={card.id}>
            <button
              type="button"
              className={`oc-cardgraph-node oc-cardgraph-${card.status}`}
              style={{ borderLeftColor: STATUS_COLOR[card.status] ?? STATUS_COLOR.unknown }}
              onClick={() => onOpenCard?.(card)}
              // 可访问名说的是**这个按钮会做什么**,不只是它是什么 ——
              // 读屏用户听到的是"查看 Card 详情:xxx",而不是一串状态词。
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
        边只对读屏与断言有意义(能看见的人直接看图),故 sr-only。
        但**必须存在** —— 否则读屏用户拿到的是一堆孤立的卡,依赖关系整个丢了。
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
