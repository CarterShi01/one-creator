import { useMemo, useState } from "react";
import { Highlight } from "../Highlight";
import { SortableTh } from "../SortableTh";
import { EmptyState } from "../States";
import { useSort, type SortAccessors } from "../../table";
import { useParam } from "../../url";
import {
  BUCKET_HINT,
  BUCKET_ORDER,
  GAP_HINT,
  GAP_LABEL,
  GAP_ORDER,
  HEALTH_RANK,
  HEALTH_TONE,
  LAYER_HINT,
  LAYER_LABEL,
  LAYER_ORDER,
  backingRows,
  exceptions,
  flatten,
  gapsOf,
  matchRow,
  rowSeverity,
  type BackingRow,
  type GapKind,
  type InfraRow,
} from "./model";
import type { InfraGroup } from "../../types";
import type { ResourceObjectRef } from "../../resource-object";

const INFRA_SORT: SortAccessors<InfraRow> = {
  name: (r) => r.name,
  health: (r) => HEALTH_RANK[r.health] ?? 0,
  bucket: (r) => r.bucket,
  layer: (r) => {
    const i = (LAYER_ORDER as readonly string[]).indexOf(r.layer);
    // an unknown layer sorts last, not first — a newly appeared layer
    // should not displace the host layer from the head of the dependency chain
    return i < 0 ? LAYER_ORDER.length : i;
  },
  declared: (r) => r.declared_in ?? "",
};

/**
 * The infra domain answers "what can I command."
 *
 * Three structural problems with the earlier version: it built one tree by
 * category alone, demoting layer — the other half of infra's two
 * dimensions — to a small line inside a card, even though "a lower layer
 * failing takes everything above it down" is only visible when sorted by
 * layer. Every category rendered as a heading plus "nothing needs
 * attention" plus a collapsed count — five categories were five repeats of
 * the same empty statement, and three of those categories' atoms are
 * entirely made of a checker-unreachable status (things the health checker
 * cannot reach across machines), so they permanently sat collapsed — on the
 * page, those categories effectively did not exist. And every atom rendered
 * as an eight-line card; dozens of atoms laid out that way became a wall,
 * whose only effect was to make people not read it.
 *
 * This version is one table, three lenses (by category, by layer, and which
 * card is missing), plus a top alert band and a detail drawer — the table
 * for scanning, the drawer for looking something up, alerts always on top,
 * each thing in its own place.
 *
 * The third lens is not another ordering of the same question the first two
 * ask: category and layer both answer "what do I have," this one answers
 * "what am I missing." In the first two lenses, a gap can only be found by
 * a person scanning dozens of rows by hand, and something nobody is looking
 * for might as well not exist.
 */
export function InfraView({
  groups,
  findings = [],
  onOpenObject,
}: {
  groups: InfraGroup[];
  /** Declaration-layer structural findings, kept separate from runtime
  alerts — one is fixed by restarting, the other by editing YAML. */
  findings?: string[];
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  // both the grouping dimension and the search term live in the URL, so a
  // debugging state like "grouped by layer, filtered to checker-related"
  // can be handed off to another machine
  const [axis, setAxis] = useParam("axis", { defaultValue: "bucket" });
  const group: "bucket" | "layer" | "gap" | "backing" =
    axis === "layer" ? "layer"
      : axis === "gap" ? "gap"
      : axis === "backing" ? "backing"
      : "bucket";
  const [query, setQuery] = useParam("q");
  const [bucketRaw, setBucketRaw] = useParam("bucket");
  const bucket = bucketRaw || null;
  const [onlyCritical, setOnlyCritical] = useState(false);

  const all = useMemo(() => flatten(groups), [groups]);
  const alerts = useMemo(() => exceptions(all), [all]);
  // the fourth lens: a capability and the component backing it. Neither
  // the roster nor the catalog can answer this — they say what is bound,
  // not whether it works
  const backing = useMemo(() => backingRows(all), [all]);
  const backingDown = backing.filter((b) => b.backing.health === "red").length;

  const rows = useMemo(
    () =>
      all
        .filter((r) => matchRow(r, query))
        .filter((r) => !bucket || r.bucket === bucket)
        .filter((r) => !onlyCritical || r.critical),
    [all, query, bucket, onlyCritical],
  );

  // the grouping key and order switch with the dimension; all three use a
  // fixed order that never reshuffles with the data — the order itself is information
  const sections = useMemo(() => {
    if (group === "gap") {
      // one atom can appear in multiple tiers here — each tier is a to-do,
      // not a classification. Deduplicating would silently drop a second
      // to-do (absent and also lacking a recovery path are two separate
      // things)
      return GAP_ORDER.map((key: GapKind) => ({
        key,
        label: GAP_LABEL[key],
        hint: GAP_HINT[key],
        items: rows.filter((r) => gapsOf(r).includes(key)),
      })).filter((s) => s.items.length > 0);
    }
    const keys = group === "bucket" ? BUCKET_ORDER : LAYER_ORDER;
    return keys
      .map((key) => ({
        key,
        label: group === "bucket" ? key : (LAYER_LABEL[key] ?? key),
        hint: group === "bucket" ? BUCKET_HINT[key] : LAYER_HINT[key],
        items: rows.filter((r) => (group === "bucket" ? r.bucket === key : r.layer === key)),
      }))
      .filter((s) => s.items.length > 0);
  }, [rows, group]);

  const stats = useMemo(
    () => ({
      total: all.length,
      critical: all.filter((r) => r.critical).length,
      red: all.filter((r) => r.health === "red").length,
      missing: all.filter((r) => !r.presence).length,
    }),
    [all],
  );

  // the lens badge counts atoms with a gap, not gaps themselves — the
  // badge answers "how many cards need attention," not "how many to-do
  // slots exist in total"
  const gapCount = useMemo(() => all.filter((r) => gapsOf(r).length > 0).length, [all]);

  return (
    <div className="oc-portal">
      <div className="min-w-0 grid gap-3.5">
        <div className="oc-statstrip">
          <Stat label="能力原子" value={stats.total} />
          <Stat label="承重" value={stats.critical} note="坏了会疼" />
          <Stat label="故障" value={stats.red} tone={stats.red > 0} />
          <Stat label="未落实" value={stats.missing} note="声明了但不在手上" tone={stats.missing > 0} />
        </div>

        {alerts.length > 0 && (
          <section className="grid gap-2">
            <span className="oc-eyebrow">需要你处理</span>
            {alerts.map(({ row, severity }) => (
              <button
                key={`${row.bucket}:${row.name}`}
                type="button"
                onClick={() => onOpenObject({ kind: "infra", id: row.name })}
                className="oc-surface flex items-center gap-2.5 px-3 py-2.5 text-left"
              >
                <span
                  className="block h-[7px] w-[7px] flex-none rounded-full"
                  style={{ background: severity === "critical" ? "var(--crit)" : "var(--warn)" }}
                  aria-hidden
                />
                <span className="mono flex-none" style={{ color: "var(--ink)" }}>
                  {row.name}
                </span>
                <span className="min-w-0 flex-1 truncate text-xs" style={{ color: "var(--muted)" }}>
                  {row.health === "red"
                    ? "体检为红"
                    : (row.expectations?.length ?? 0) === 0
                      ? "承重却没有任何断言看着它"
                      : "承重能力不在手上"}
                  {" · "}
                  {row.recover_how ?? "未声明恢复路径"}
                </span>
                {/* blast radius sits at the row's end and is exempt from
                    truncation — it is the number that decides what to fix
                    first, and losing it to truncation is the same as not
                    having it. */}
                {(row.impacted_capabilities?.length ?? 0) > 0 && (
                  <span
                    className="mono flex-none text-[11px]"
                    style={{ color: "var(--warn)" }}
                    title={`这条红会让这些能力静默失能:${row.impacted_capabilities.join(" / ")}`}
                  >
                    失能 {row.impacted_capabilities.length}
                  </span>
                )}
              </button>
            ))}
          </section>
        )}

        {findings.length > 0 && <FindingsBand findings={findings} />}

        <div className="oc-lensbar">
          <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="分组维度">
            <button
              type="button"
              role="tab"
              aria-selected={group === "bucket"}
              onClick={() => setAxis("bucket")}
              className="oc-lens"
              title="产能视角:我能调动什么牌"
            >
              按桶
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={group === "layer"}
              onClick={() => setAxis("layer")}
              className="oc-lens"
              title="拓扑视角:它长在系统的哪一层(自下而上)"
            >
              按层
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={group === "gap"}
              onClick={() => setAxis("gap")}
              className="oc-lens"
              title="缺口视角:不在手 / 坏了 / 探不到 / 没恢复路径 —— 前两个镜头回答我有什么,这个回答我缺什么"
            >
              哪张牌不在手
              {gapCount > 0 && (
                <span className="mono" style={{ color: "var(--warn)" }}>
                  {" "}
                  {gapCount}
                </span>
              )}
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={group === "backing"}
              onClick={() => setAxis("backing")}
              className="oc-lens"
              title="能力视角:我的手现在实际能用什么 —— roster 只说 bind 了什么,不说能不能用"
            >
              能用什么
              {backingDown > 0 && (
                <span className="mono" style={{ color: "var(--crit)" }}>
                  {" "}
                  {backingDown}
                </span>
              )}
            </button>

            <span className="mx-1 h-4 w-px" style={{ background: "var(--line2)" }} />

            <button
              type="button"
              className="oc-chip"
              aria-pressed={bucket === null && !onlyCritical}
              onClick={() => {
                setBucketRaw("");
                setOnlyCritical(false);
              }}
            >
              全部
            </button>
            <button type="button" className="oc-chip" aria-pressed={onlyCritical} onClick={() => setOnlyCritical((v) => !v)}>
              只看承重
            </button>
          </div>

          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜名称 / 域 / 声明位置…"
            aria-label="搜索能力原子"
            className="oc-search"
          />
        </div>

        {group === "backing" ? (
          <BackingTable rows={backing} onSelect={(row) => onOpenObject({ kind: "infra", id: row.name })} />
        ) : sections.length === 0 ? (
          // "empty" under the gap lens is good news, not "no results" —
          // using the same copy for both would read good news as a failure
          group === "gap" && !query ? (
            <EmptyState
              tone="good"
              title="没有缺口:牌都在手上、都能探到、都有恢复路径"
              hint="换「按桶 / 按层」看存量"
            />
          ) : (
            <EmptyState
              title="没有匹配的能力原子"
              hint={query ? `没有名称 / 域 / 声明位置包含“${query}”的条目` : "当前筛选条件下一条都没剩"}
            />
          )
        ) : (
          sections.map((s) => (
            <section key={s.key} className="grid gap-1.5">
              <div className="flex items-baseline gap-2">
                <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }} title={s.hint}>
                  {s.label}
                </h2>
                <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
                  {s.items.length}
                </span>
              </div>
              <InfraTable
                rows={s.items}
                query={query}
                onSelect={(row) => onOpenObject({ kind: "infra", id: row.name })}
              />
            </section>
          ))
        )}
      </div>

    </div>
  );
}

/**
 * Declaration-layer structural findings, deliberately kept apart from the
 * alert band and collapsed by default.
 *
 * The split criterion is where the fix happens: a red in the alert band
 * means a service is sick (restart it, check logs), while these mean a
 * declaration is sick (edit the YAML). Mixing the two into one band would
 * force a person to sort them before they could act — a sort the interface
 * should have already done for them.
 *
 * Collapsed by default because these are slow variables — a broken
 * reference does not fix itself and does not suddenly get worse either —
 * and placing them alongside health-checker reds would compete for
 * attention, the one scarce resource on this panel.
 */
function FindingsBand({ findings }: { findings: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="grid gap-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="oc-surface flex items-center gap-2.5 px-3 py-2 text-left"
      >
        <span className="oc-eyebrow flex-none">声明对不上</span>
        <span className="mono flex-none" style={{ color: "var(--warn)" }}>
          {findings.length}
        </span>
        <span className="min-w-0 flex-1 truncate text-xs" style={{ color: "var(--muted)" }}>
          这些不是服务坏了,是 infra/core/ 的声明本身对不上 —— 去改 YAML,不是去重启
        </span>
        <span className="flex-none text-xs" style={{ color: "var(--muted)" }} aria-hidden>
          {open ? "收起" : "展开"}
        </span>
      </button>
      {open && (
        <ul className="oc-surface m-0 grid list-none gap-1.5 px-3 py-2.5">
          {findings.map((line) => (
            <li key={line} className="text-xs leading-relaxed" style={{ color: "var(--ink)" }}>
              {line}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * The fourth lens: what my hands can actually use right now.
 *
 * This view's question is "what can I command," but the first three lenses
 * all answer in terms of components, while what a founder actually commands
 * is capability. The bridge is the backed-by edge: a capability with a live
 * transport necessarily maps to an infra object, and that object failing
 * silently disables the capability — neither the roster nor the catalog can
 * answer this, they only say what is bound.
 *
 * Deliberately only three columns: capability, backend, backend status. Not
 * repeating layer or category here — switching lenses is meant to switch
 * the question, and re-laying the same columns would not be a switch at all.
 */
function BackingTable({ rows, onSelect }: { rows: BackingRow[]; onSelect: (row: InfraRow) => void }) {
  if (rows.length === 0) {
    return (
      <EmptyState
        title="没有一条能力落到 infra 对象上"
        hint="只有 catalog 里 transport:http 的能力才有后端;stdio 的用时起用完走,本就不该有"
      />
    );
  }
  return (
    <table className="oc-table oc-table-fixed">
      <thead>
        <tr>
          <th className="w-[190px]">能力</th>
          <th>撑着它的组件</th>
          <th className="w-[220px]">后端状态</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ capability, backing }) => (
          <tr
            key={`${capability}:${backing.name}`}
            onClick={() => onSelect(backing)}
            style={{ cursor: "pointer" }}
          >
            <td className="mono" style={{ color: "var(--ink)" }}>
              {capability}
            </td>
            <td className="mono text-xs" style={{ color: "var(--muted)" }}>
              {backing.name}
            </td>
            <td className="text-xs" style={{ color: HEALTH_TONE[backing.health].color }}>
              {HEALTH_TONE[backing.health].label}
              {backing.health === "red" && (
                <span style={{ color: "var(--muted)" }}> · 这个能力现在用不了</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function InfraTable({
  rows,
  query,
  onSelect,
}: {
  rows: InfraRow[];
  query: string;
  onSelect: (r: InfraRow) => void;
}) {
  // sort state is shared across one URL param — five segments each with
  // their own sort order would only create confusion
  const { sorted, state, toggle } = useSort(rows, INFRA_SORT, "sortInfra");

  return (
    <table className="oc-table oc-table-fixed">
      <thead>
        <tr>
          {/*
            column meaning is fixed. Columns used to swap meaning depending
            on the grouping dimension, so switching views meant re-reading
            the header — doubling cognitive cost to save one column's width.
            The domain field moved into the drawer, since it is not
            something to compare while scanning.
          */}
          <SortableTh label="名称" sortKey="name" state={state} onToggle={toggle} className="w-[230px]" />
          <SortableTh label="状态" sortKey="health" state={state} onToggle={toggle} className="w-[76px]" title="按健康排序 —— 降序把红的顶上来" />
          <SortableTh label="桶" sortKey="bucket" state={state} onToggle={toggle} className="w-[92px]" />
          <SortableTh label="层" sortKey="layer" state={state} onToggle={toggle} className="w-[110px]" />
          <SortableTh label="声明于" sortKey="declared" state={state} onToggle={toggle} />
        </tr>
      </thead>
      <tbody>
        {sorted.map((row) => {
          const tone = HEALTH_TONE[row.health];
          const severity = rowSeverity(row);
          return (
            <tr
              key={`${row.bucket}:${row.name}`}
              tabIndex={0}
              onClick={() => onSelect(row)}
              onKeyDown={(e) => e.key === "Enter" && onSelect(row)}
            >
              <td className="mono" style={{ color: "var(--ink)" }}>
                <span className="flex items-center gap-2">
                  <span
                    className="block h-[6px] w-[6px] flex-none rounded-full"
                    style={{ background: severity ? (severity === "critical" ? "var(--crit)" : "var(--warn)") : tone.color }}
                    aria-hidden
                  />
                  <span className="truncate" title={row.name}>
                    <Highlight text={row.name} query={query} />
                  </span>
                  {row.critical && (
                    <span className="flex-none text-[10px]" style={{ color: "var(--accent)" }} title="承重:坏了会疼">
                      ●
                    </span>
                  )}
                </span>
              </td>
              <td style={{ color: tone.color }}>{tone.label}</td>
              <td style={{ color: "var(--muted)" }}>{row.bucket}</td>
              <td style={{ color: "var(--muted)" }}>{LAYER_LABEL[row.layer] ?? row.layer}</td>
              <td className="mono" style={{ color: "var(--muted)" }} title={row.declared_in ?? "未声明"}>
                <Highlight text={row.declared_in ?? "未声明"} query={query} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Stat({ label, value, note, tone }: { label: string; value: number; note?: string; tone?: boolean }) {
  return (
    <div className="oc-stat">
      <span className="oc-eyebrow">{label}</span>
      <strong className="mono text-[22px] leading-none" style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>
        {value}
      </strong>
      {note && (
        <span className="truncate text-[11px]" style={{ color: "var(--muted)" }} title={note}>
          {note}
        </span>
      )}
    </div>
  );
}
