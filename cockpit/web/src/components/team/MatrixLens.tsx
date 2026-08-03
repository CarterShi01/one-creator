import { useMemo, useState } from "react";
import type { TeamPortal } from "../../types";
import type { Selection } from "./TeamPortalView";

/**
 * L2 复用矩阵 —— 行=资源 · 列=角色,单元格三态:**直接持有 / 就近继承 / 无**。
 *
 * 为什么是矩阵不是关系图(team-portal-ui.md §6):110×37 的稠密二部关系用 node-link
 * 必然糊成毛球;矩阵在这个规模的"共邻/成组"任务上有实证优势,而**排序是命门** ——
 * 行按复用数降序、列按部门聚在一起,对角块自己就浮出来:哪几样本事是全队公用的、
 * 哪个部门自成一体、谁是孤岛。不排序的矩阵等于噪声。
 *
 * 三态里的"继承"是 v2 selector 独有的信号(组级 binding 就近覆盖),旧 UI 没有。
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

  // 部门换档处画一条竖分隔:让"资源簇 ↔ 部门簇"的对角块看得出来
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
