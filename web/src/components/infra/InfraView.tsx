import { useMemo, useState } from "react";
import { InfraDrawer } from "./InfraDrawer";
import {
  BUCKET_HINT,
  BUCKET_ORDER,
  HEALTH_TONE,
  LAYER_HINT,
  LAYER_LABEL,
  LAYER_ORDER,
  exceptions,
  flatten,
  matchRow,
  rowSeverity,
  type InfraRow,
} from "./model";
import type { InfraGroup } from "../../types";

/**
 * 基建域 —— "我能调动什么"(ADR-0065 的问句)。
 *
 * **原来那一版为什么不合理**(三条,都是结构性的):
 *
 * 1. 只按桶建了一棵树,把 ADR-0068 的另一半 —— **层** —— 降级成了卡片里的一行小字。
 *    可"底层塌了上面全塌"这件事只有按层排才看得见。
 * 2. 每个桶都长成「标题 + 无需关注项 + 查看存量(N)→」。五个桶就是五遍同样的空话,
 *    而机器 / 硬件 / 手 三个桶的原子全是 `health:"skip"`(doctor 探不到跨机的东西),
 *    于是它们**永远落在折叠里** —— 页面上等于没有 agent 和 machine 这两个桶。
 * 3. 每条原子渲染成一张八行的卡。34 条原子铺开是一堵墙,而墙的唯一作用是让人不看它。
 *
 * **这一版**:一张表,两种分组(按桶 / 按层)+ 顶部异常带 + 详情抽屉。
 * 表能扫、抽屉能查、异常永远在最上面,三件事各归其位。
 */
export function InfraView({ groups }: { groups: InfraGroup[] }) {
  const [group, setGroup] = useState<"bucket" | "layer">("bucket");
  const [query, setQuery] = useState("");
  const [bucket, setBucket] = useState<string | null>(null);
  const [onlyCritical, setOnlyCritical] = useState(false);
  const [selected, setSelected] = useState<InfraRow | null>(null);

  const all = useMemo(() => flatten(groups), [groups]);
  const alerts = useMemo(() => exceptions(all), [all]);

  const rows = useMemo(
    () =>
      all
        .filter((r) => matchRow(r, query))
        .filter((r) => !bucket || r.bucket === bucket)
        .filter((r) => !onlyCritical || r.critical),
    [all, query, bucket, onlyCritical],
  );

  // 分组键与顺序随维度切换;两边都用"固定顺序,不随数据变" —— 顺序本身是信息
  const sections = useMemo(() => {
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

  return (
    <div className={selected ? "oc-portal has-drawer" : "oc-portal"}>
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
                onClick={() => setSelected(row)}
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
                  {row.health === "red" ? "体检为红" : "承重能力不在手上"} ·{" "}
                  {row.recover_how ?? "未声明恢复路径"}
                </span>
              </button>
            ))}
          </section>
        )}

        <div className="oc-lensbar">
          <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="分组维度">
            <button
              type="button"
              role="tab"
              aria-selected={group === "bucket"}
              onClick={() => setGroup("bucket")}
              className="oc-lens"
              title="产能视角:我能调动什么牌"
            >
              按桶
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={group === "layer"}
              onClick={() => setGroup("layer")}
              className="oc-lens"
              title="拓扑视角:它长在系统的哪一层(自下而上)"
            >
              按层
            </button>

            <span className="mx-1 h-4 w-px" style={{ background: "var(--line2)" }} />

            <button
              type="button"
              className="oc-chip"
              aria-pressed={bucket === null && !onlyCritical}
              onClick={() => {
                setBucket(null);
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

        {sections.length === 0 ? (
          <p className="oc-surface m-0 px-3 py-2.5" style={{ color: "var(--muted)" }}>
            没有匹配的能力原子
          </p>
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
              <InfraTable rows={s.items} showDomain={group === "bucket"} selected={selected} onSelect={setSelected} />
            </section>
          ))
        )}
      </div>

      <InfraDrawer row={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

function InfraTable({
  rows,
  showDomain,
  selected,
  onSelect,
}: {
  rows: InfraRow[];
  showDomain: boolean;
  selected: InfraRow | null;
  onSelect: (r: InfraRow) => void;
}) {
  return (
    <table className="oc-table oc-table-fixed">
      <thead>
        <tr>
          <th className="w-[210px]">名称</th>
          <th className="w-[68px]">状态</th>
          <th className="w-[100px]">{showDomain ? "域" : "桶"}</th>
          <th className="w-[110px]">{showDomain ? "层" : "域"}</th>
          <th>声明于</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const tone = HEALTH_TONE[row.health];
          const severity = rowSeverity(row);
          return (
            <tr
              key={`${row.bucket}:${row.name}`}
              tabIndex={0}
              aria-selected={selected?.name === row.name}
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
                  <span className="truncate">{row.name}</span>
                  {row.critical && (
                    <span className="flex-none text-[10px]" style={{ color: "var(--accent)" }} title="承重:坏了会疼">
                      ●
                    </span>
                  )}
                </span>
              </td>
              <td style={{ color: tone.color }}>{tone.label}</td>
              <td style={{ color: "var(--muted)" }}>{showDomain ? (row.domain ?? "—") : row.bucket}</td>
              <td style={{ color: "var(--muted)" }}>
                {showDomain ? (LAYER_LABEL[row.layer] ?? row.layer) : (row.domain ?? "—")}
              </td>
              <td className="mono" style={{ color: "var(--muted)" }} title={row.declared_in}>
                {row.declared_in ?? "infra/system.yaml"}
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
