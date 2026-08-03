import { useMemo, useState } from "react";
import { Facets, HandTag, KindTag, ReuseBar, SeverityDot } from "./bits";
import { matchResource, matchRole, tally } from "./util";
import { Highlight } from "../Highlight";
import { SortableTh } from "../SortableTh";
import { EmptyState } from "../States";
import { useSort, type SortAccessors } from "../../table";
import { useParam } from "../../url";
import type { TeamHealthItem, TeamResource, TeamRole } from "../../types";
import type { Selection } from "./TeamPortalView";

/** 列取值器提到模块顶层:它们是常量,放在组件里每次 render 都是新对象,会把 useMemo 拖坠。 */
const ROLE_SORT: SortAccessors<TeamRole> = {
  name: (r) => r.name,
  division: (r) => r.division,
  hand: (r) => r.hand,
  resources: (r) => r.resource_count,
};

const RESOURCE_SORT: SortAccessors<TeamResource> = {
  name: (r) => r.name,
  kind: (r) => r.kind,
  consumers: (r) => r.consumers.length,
};

/**
 * L4 花名册 —— "我有谁"。按 division 分组的表,不是组织树:
 * 37 个角色的树在 214px 主区里只会更难扫,而管理者的真实问句是"谁能干这个"。
 */
export function RosterLens({
  roster,
  query,
  selected,
  onSelect,
}: {
  roster: TeamRole[];
  query: string;
  selected: Selection;
  onSelect: (s: Selection) => void;
}) {
  const [divisionRaw, setDivisionRaw] = useParam("division");
  const division = divisionRaw || null;
  const [hand, setHand] = useState<string | null>(null);

  const rows = useMemo(
    () =>
      roster
        .filter((r) => matchRole(r, query))
        .filter((r) => !division || r.division === division)
        .filter((r) => !hand || r.hand === hand)
        .sort((a, b) => a.division.localeCompare(b.division) || b.resource_count - a.resource_count),
    [roster, query, division, hand],
  );

  // 未点表头时 sorted === rows(保持上面那个有信息量的默认序)
  const { sorted, state, toggle } = useSort(rows, ROLE_SORT, "sortRoster");

  const maxRes = Math.max(1, ...roster.map((r) => r.resource_count));

  return (
    <div className="grid gap-3">
      <div className="grid gap-1.5">
        <Facets
          label="部门"
          options={tally(roster, (r) => r.division)}
          value={division}
          onChange={(value) => setDivisionRaw(value ?? "")}
        />
        <Facets label="手" options={tally(roster, (r) => r.hand)} value={hand} onChange={setHand} />
      </div>

      <Counted n={rows.length} total={roster.length} unit="角色" />

      <table className="oc-table">
        <thead>
          <tr>
            <SortableTh label="角色" sortKey="name" state={state} onToggle={toggle} />
            <SortableTh label="部门" sortKey="division" state={state} onToggle={toggle} />
            <SortableTh label="手" sortKey="hand" state={state} onToggle={toggle} />
            <SortableTh label="装备" sortKey="resources" state={state} onToggle={toggle} className="w-[120px]" />
            <th scope="col">职责</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={r.name}
              tabIndex={0}
              aria-selected={selected?.kind === "role" && selected.name === r.name}
              onClick={() => onSelect({ kind: "role", name: r.name })}
              onKeyDown={(e) => e.key === "Enter" && onSelect({ kind: "role", name: r.name })}
            >
              <td className="mono whitespace-nowrap" style={{ color: "var(--ink)" }}>
                {r.is_orchestrator && (
                  <span title="编排器:能拆卡派活" style={{ color: "var(--accent)" }}>
                    ◆{" "}
                  </span>
                )}
                <Highlight text={r.name} query={query} />
              </td>
              <td style={{ color: "var(--muted)" }}>
                <Highlight text={r.division} query={query} />
              </td>
              <td>
                <HandTag hand={r.hand} />
              </td>
              <td>
                <ReuseBar n={r.resource_count} max={maxRes} />
              </td>
              <td style={{ color: "var(--ink-dim)" }}>
                {/* 截断必须配 tooltip:看不到全文又没地方看全文,等于这一列不存在 */}
                <span className="oc-clamp" title={r.does}>
                  <Highlight text={r.does} query={query} />
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty />}
    </div>
  );
}

/**
 * L1 目录 —— "我有什么本事"。资源是一等公民(resource-centric 的心智转向),
 * `consumers` 是反向依赖:0 消费者 = 孤儿,这一列本身就是治理信号。
 */
export function CatalogLens({
  resources,
  query,
  selected,
  onSelect,
}: {
  resources: TeamResource[];
  query: string;
  selected: Selection;
  onSelect: (s: Selection) => void;
}) {
  const [kind, setKind] = useState<string | null>(null);
  const [onlyOrphan, setOnlyOrphan] = useState(false);

  const rows = useMemo(
    () =>
      resources
        .filter((r) => matchResource(r, query))
        .filter((r) => !kind || r.kind === kind)
        .filter((r) => !onlyOrphan || r.orphan)
        .sort((a, b) => b.consumers.length - a.consumers.length || a.name.localeCompare(b.name)),
    [resources, query, kind, onlyOrphan],
  );

  const { sorted, state, toggle } = useSort(rows, RESOURCE_SORT, "sortCatalog");

  const maxUse = Math.max(1, ...resources.map((r) => r.consumers.length));
  const orphans = resources.filter((r) => r.orphan).length;

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Facets label="类别" options={tally(resources, (r) => r.kind)} value={kind} onChange={setKind} />
        {orphans > 0 && (
          <button type="button" className="oc-chip" aria-pressed={onlyOrphan} onClick={() => setOnlyOrphan((v) => !v)}>
            只看孤儿 <span className="mono ml-1 opacity-60">{orphans}</span>
          </button>
        )}
      </div>

      <Counted n={rows.length} total={resources.length} unit="资源" />

      <table className="oc-table">
        <thead>
          <tr>
            <SortableTh label="资源" sortKey="name" state={state} onToggle={toggle} />
            <SortableTh label="类别" sortKey="kind" state={state} onToggle={toggle} className="w-[86px]" />
            <SortableTh
              label="被谁在用"
              sortKey="consumers"
              state={state}
              onToggle={toggle}
              className="w-[120px]"
              title="按复用数排序 —— 升序就是把孤儿顶上来"
            />
            <th scope="col">做什么</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={`${r.kind}:${r.name}`}
              tabIndex={0}
              aria-selected={selected?.kind === "resource" && selected.name === r.name}
              onClick={() => onSelect({ kind: "resource", name: r.name })}
              onKeyDown={(e) => e.key === "Enter" && onSelect({ kind: "resource", name: r.name })}
            >
              <td className="mono" style={{ color: r.orphan ? "var(--warn)" : "var(--ink)" }}>
                <Highlight text={r.name} query={query} />
              </td>
              <td>
                <KindTag kind={r.kind} />
              </td>
              <td>
                <ReuseBar n={r.consumers.length} max={maxUse} />
              </td>
              <td style={{ color: "var(--ink-dim)" }}>
                <span className="oc-clamp" title={r.does || "未写描述"}>
                  {r.does ? (
                    <Highlight text={r.does} query={query} />
                  ) : (
                    <span style={{ color: "var(--warn)" }}>无描述</span>
                  )}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty />}
    </div>
  );
}

/**
 * L6 体检 —— 团队频道**唯一的异常来源**。
 * 每条都带"该做什么",不做纯报数:报了不知道怎么办的数,只是又一堵监控墙。
 */
export function HealthLens({ health, onSelect }: { health: TeamHealthItem[]; onSelect: (s: Selection) => void }) {
  if (health.length === 0) {
    return (
      <EmptyState
        tone="good"
        title="体检无异常"
        hint="没有孤儿资源,也没有描述太薄的角色"
      />
    );
  }

  return (
    <div className="grid gap-2">
      {health.map((h) => (
        <button
          key={`${h.kind}:${h.name}`}
          type="button"
          onClick={() => onSelect({ kind: h.kind === "orphan" ? "resource" : "role", name: h.name })}
          className="oc-surface flex items-start gap-2.5 px-3 py-2.5 text-left"
        >
          <span className="mt-1.5">
            <SeverityDot severity={h.severity} />
          </span>
          <span className="min-w-0">
            <span className="mono block" style={{ color: "var(--ink)" }}>
              {h.name}
            </span>
            <span className="block text-xs" style={{ color: "var(--muted)" }}>
              {h.detail}
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}

function Counted({ n, total, unit }: { n: number; total: number; unit: string }) {
  return (
    <small style={{ color: "var(--muted)" }}>
      {n === total ? `${total} ${unit}` : `${n} / ${total} ${unit}`}
    </small>
  );
}

function Empty() {
  return <EmptyState title="没有匹配的条目" hint="试试清掉上方的面筛选,或把搜索词改短一点" />;
}
