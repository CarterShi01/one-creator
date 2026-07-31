import type { CardGraph, CardGraphNode } from "../types";

/**
 * Card 执行子图(ADR 0083)—— **不引入任何图库**。
 *
 * 能这么做是因为两个事实:
 *   ① `subgraph()` 已经把每个节点的 `depth` 算好了 → 不需要布局算法;
 *   ② Hermes 的边是**单类型 parent→child**,图接近树 → 上 reactflow/dagre 是在为"通用图"付费。
 *
 * 布局:按 depth 分层,depth 大的在上(它们是被依赖的上游)。连边用一层绝对定位的 SVG,
 * 坐标从 DOM 无关的确定性网格算出来 —— 不测量 DOM,所以不抖、可做视觉基线。
 */

const LANE_H = 84;      // 一层的高度(含间距)
const NODE_H = 52;
const NODE_W = 170;
const GAP_X = 20;
const PAD = 12;

interface Placed {
  node: CardGraphNode;
  x: number;
  y: number;
}

function place(graph: CardGraph): { placed: Placed[]; width: number; height: number } {
  const byDepth = new Map<number, CardGraphNode[]>();
  for (const node of graph.cards) {
    const lane = byDepth.get(node.depth) ?? [];
    lane.push(node);
    byDepth.set(node.depth, lane);
  }
  // depth 大 = 上游 = 画在上面。读图方向与依赖流向一致(上游在上,结果往下汇)。
  const depths = [...byDepth.keys()].sort((a, b) => b - a);
  const widest = Math.max(1, ...[...byDepth.values()].map((lane) => lane.length));
  const width = PAD * 2 + widest * NODE_W + (widest - 1) * GAP_X;

  const placed: Placed[] = [];
  depths.forEach((depth, row) => {
    const lane = byDepth.get(depth) ?? [];
    const laneWidth = lane.length * NODE_W + (lane.length - 1) * GAP_X;
    const startX = (width - laneWidth) / 2;
    lane.forEach((node, i) => {
      placed.push({ node, x: startX + i * (NODE_W + GAP_X), y: PAD + row * LANE_H });
    });
  });
  return { placed, width, height: PAD * 2 + depths.length * LANE_H - (LANE_H - NODE_H) };
}

export function CardGraphView({ graph, onOpenCard }: {
  graph: CardGraph;
  onOpenCard?: (card: CardGraphNode) => void;
}) {
  // 单节点不是图,是一张卡 —— 画出来只是浪费读者的注意力。
  if (graph.cards.length < 2) return null;

  const { placed, width, height } = place(graph);
  const at = new Map(placed.map((p) => [p.node.id, p]));

  return (
    <div className="oc-cardgraph">
      {graph.truncated && (
        <p className="oc-cardgraph-truncated" role="status">
          ⚠ 这张图被截断了,下面不是全部依赖 —— 完整执行图在 Hermes 看板。
        </p>
      )}
      <div className="oc-cardgraph-canvas" style={{ width, height }}>
        <svg
          className="oc-cardgraph-edges"
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          aria-hidden="true"
        >
          {graph.links.map((link) => {
            const from = at.get(link.parent);
            const to = at.get(link.child);
            if (!from || !to) return null;
            const x1 = from.x + NODE_W / 2;
            const y1 = from.y + NODE_H;
            const x2 = to.x + NODE_W / 2;
            const y2 = to.y;
            const mid = (y1 + y2) / 2;
            return (
              <path
                key={`${link.parent}->${link.child}`}
                d={`M ${x1} ${y1} L ${x1} ${mid} L ${x2} ${mid} L ${x2} ${y2}`}
                className="oc-cardgraph-edge"
                fill="none"
              />
            );
          })}
        </svg>
        {placed.map(({ node, x, y }) => onOpenCard ? (
          <button
            key={node.id}
            type="button"
            className={`oc-cardgraph-node oc-cardgraph-interactive oc-cardgraph-${node.status}`}
            style={{ left: x, top: y, width: NODE_W, height: NODE_H }}
            title={`查看 Card:${node.title}(${node.status})`}
            aria-label={`查看 Card 详情:${node.title}`}
            onClick={() => onOpenCard(node)}
          >
            <CardNodeContent node={node} />
          </button>
        ) : (
          <div
            key={node.id}
            className={`oc-cardgraph-node oc-cardgraph-${node.status}`}
            style={{ left: x, top: y, width: NODE_W, height: NODE_H }}
            title={`${node.title}(${node.status})`}
          >
            <CardNodeContent node={node} />
          </div>
        ))}
      </div>
    </div>
  );
}

function CardNodeContent({ node }: { node: CardGraphNode }) {
  return (
    <>
      <span className="oc-cardgraph-title">{node.title}</span>
      <span className="oc-cardgraph-meta">{node.assignee ?? "未指派"} · {node.status}</span>
    </>
  );
}
