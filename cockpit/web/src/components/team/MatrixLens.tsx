import { useMemo, useState } from "react";
import type { TeamPortal } from "../../types";
import type { Selection } from "./TeamPortalView";

/**
 * The reuse matrix lens: rows are resources, columns are roles, each cell
 * a three-state value — directly held, inherited from the nearest
 * override, or none.
 *
 * Why a matrix rather than a relationship graph: a dense bipartite
 * relationship at this scale would turn a node-link diagram into an
 * unreadable tangle; a matrix has a real advantage for spotting shared
 * neighbors and clusters at this size, and sort order is everything —
 * rows ranked by reuse count descending, columns grouped by division,
 * and the diagonal blocks surface on their own: which capabilities are
 * shared across the whole team, which division stands alone, who's an
 * island. An unsorted matrix is just noise.
 *
 * The inherited state is a signal unique to the newer selector logic
 * (a group-level binding overriding by nearest scope), absent from the
 * older UI.
 */
export function MatrixLens({
  portal,
  query,
  onSelect,
}: {
  portal: TeamPortal;
  query: string;
  onSelect: (s: Selection) => void;
}) {
  const [showAll, setShowAll] = useState(false);
  const [hover, setHover] = useState<{ row: string; col: string } | null>(null);

  const cols = useMemo(
    () => [...portal.roster].sort((a, b) => a.division.localeCompare(b.division) || a.name.localeCompare(b.name)),
    [portal.roster],
  );

  const ranked = useMemo(
    () =>
      portal.resources
        .filter((r) => r.consumers.length > 0)
        .filter((r) => !query || r.name.toLowerCase().includes(query.toLowerCase()))
        .sort((a, b) => b.consumers.length - a.consumers.length || a.name.localeCompare(b.name)),
    [portal.resources, query],
  );

  const TOP = 24;
  const rows = showAll ? ranked : ranked.slice(0, TOP);

  // a vertical divider is drawn at each division boundary, making the
  // resource-cluster-to-division-cluster diagonal blocks visible
  const divisionEdge = useMemo(() => {
    const set = new Set<string>();
    cols.forEach((c, i) => {
      if (i > 0 && cols[i - 1].division !== c.division) set.add(c.name);
    });
    return set;
  }, [cols]);

  if (ranked.length === 0) {
    return (
      <p className="oc-surface m-0 px-3 py-2.5" style={{ color: "var(--muted)" }}>
        没有匹配的资源
      </p>
    );
  }

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Legend />
        <small style={{ color: "var(--muted)" }}>
          行按复用数降序 · 列按部门聚组{hover && ` · ${hover.row} × ${hover.col}`}
        </small>
      </div>

      <div className="oc-matrix-wrap">
        <div
          className="oc-matrix"
          style={{ gridTemplateColumns: `var(--oc-matrix-label) repeat(${cols.length}, var(--oc-matrix-cell))` }}
        >
          <div className="oc-matrix-corner" />
          {cols.map((c) => (
            <button
              key={c.name}
              type="button"
              title={`${c.name} · ${c.division}`}
              onClick={() => onSelect({ kind: "role", name: c.name })}
              className={`oc-matrix-colhead${divisionEdge.has(c.name) ? " oc-matrix-edge" : ""}${
                hover?.col === c.name ? " is-hot" : ""
              }`}
            >
              <span>{c.name}</span>
            </button>
          ))}

          {rows.map((r) => (
            <Row
              key={r.name}
              name={r.name}
              kind={r.kind}
              cols={cols}
              direct={new Set(r.consumers.filter((x) => !r.inherited.includes(x)))}
              inherited={new Set(r.inherited)}
              divisionEdge={divisionEdge}
              hover={hover}
              onHover={setHover}
              onSelect={onSelect}
            />
          ))}
        </div>
      </div>

      {ranked.length > TOP && (
        <button type="button" className="oc-more" onClick={() => setShowAll((v) => !v)}>
          <span>{showAll ? "只看复用最高的 24 条" : `展开其余 ${ranked.length - TOP} 条被用到的资源`}</span>
          <span aria-hidden>{showAll ? "↑" : "→"}</span>
        </button>
      )}
    </div>
  );
}

function Row({
  name,
  kind,
  cols,
  direct,
  inherited,
  divisionEdge,
  hover,
  onHover,
  onSelect,
}: {
  name: string;
  kind: string;
  cols: TeamPortal["roster"];
  direct: Set<string>;
  inherited: Set<string>;
  divisionEdge: Set<string>;
  hover: { row: string; col: string } | null;
  onHover: (h: { row: string; col: string } | null) => void;
  onSelect: (s: Selection) => void;
}) {
  return (
    <>
      <button
        type="button"
        title={`${name} · ${kind} · ${direct.size + inherited.size} 个角色在用`}
        onClick={() => onSelect({ kind: "resource", name })}
        className={`oc-matrix-rowhead${hover?.row === name ? " is-hot" : ""}`}
      >
        <span className="mono truncate">{name}</span>
      </button>
      {cols.map((c) => {
        const state = direct.has(c.name) ? "direct" : inherited.has(c.name) ? "inherited" : "none";
        return (
          <div
            key={c.name}
            role="gridcell"
            aria-label={`${name} × ${c.name}:${state === "direct" ? "直接持有" : state === "inherited" ? "继承" : "无"}`}
            onMouseEnter={() => onHover({ row: name, col: c.name })}
            onMouseLeave={() => onHover(null)}
            className={`oc-cell oc-cell-${state}${divisionEdge.has(c.name) ? " oc-matrix-edge" : ""}${
              hover && (hover.row === name || hover.col === c.name) ? " is-hot" : ""
            }`}
          />
        );
      })}
    </>
  );
}

function Legend() {
  return (
    <div className="flex items-center gap-3 text-xs" style={{ color: "var(--muted)" }}>
      <span className="flex items-center gap-1.5">
        <i className="oc-cell oc-cell-direct oc-legend" /> 直接持有
      </span>
      <span className="flex items-center gap-1.5">
        <i className="oc-cell oc-cell-inherited oc-legend" /> 就近继承
      </span>
      <span className="flex items-center gap-1.5">
        <i className="oc-cell oc-cell-none oc-legend" /> 无
      </span>
    </div>
  );
}
