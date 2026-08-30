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
import { RouteLink } from "../RouteLink";

const INFRA_SORT: SortAccessors<InfraRow> = {
  name: (r) => r.name,
  health: (r) => HEALTH_RANK[r.health] ?? 0,
  bucket: (r) => r.bucket,
  layer: (r) => {
    const i = (LAYER_ORDER as readonly string[]).indexOf(r.layer);
    // 未知层排到最后而不是最前(-1):新出现的层不该顶掉 host 那条依赖链的头
    return i < 0 ? LAYER_ORDER.length : i;
  },
  declared: (r) => r.declared_in ?? "",
};

/**
 * 基建域 —— "我能调动什么"(ADR-0065 的问句)。
 *
 * **原来那一版为什么不合理**(三条,都是结构性的):
 *
 * 1. 只按桶建了一棵树,把 ADR-0068 的另一半 —— **层** —— 降级成了卡片里的一行小字。
 *    可"底层塌了上面全塌"这件事只有按层排才看得见。
 * 2. 每个桶都长成「标题 + 无需关注项 + 查看存量(N)→」。五个桶就是五遍同样的空话,
 *    而机器 / 硬件 / 手 三个桶的原子全是 `health:"skip"`(doctor 探不到跨机的东西),
 *    于是它们**永远落在折叠里** —— 页面上等于没有 Hand 和 Machine 这两个桶。
 * 3. 每条原子渲染成一张八行的卡。几十条原子铺开是一堵墙,而墙的唯一作用是让人不看它。
 *
 * **这一版**:一张表,三个镜头(按桶 / 按层 / **哪张牌不在手**)+ 顶部异常带 + 详情抽屉。
 * 表能扫、抽屉能查、异常永远在最上面,三件事各归其位。
 *
 * ★ 第三个镜头与前两个**不是同一个问题的两种排法**:按桶/按层回答"我有什么",
 *   它回答"**我缺什么**"。缺口那一面在前两个镜头里只能靠人自己在几十行里找,
 *   而"没人在找的东西 = 不存在"。
 */
export function InfraView({
  groups,
  findings = [],
  onOpenObject,
}: {
  groups: InfraGroup[];
  /** 声明层的结构性问题。**与运行时的红分开**:那个去重启,这个去改 YAML。 */
  findings?: string[];
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  // 分组维度与搜索词都进 URL:"按层看、只看 doctor 相关"这种排查现场才能发给另一台机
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
  // 第四镜头:能力 ↔ 撑着它的组件。roster / catalog 都答不了这一面 ——
  // 它们只说 bind 了什么,不说**能不能用**。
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

  // 分组键与顺序随维度切换;三边都用"固定顺序,不随数据变" —— 顺序本身是信息
  const sections = useMemo(() => {
    if (group === "gap") {
      // ★ 这里一条原子可能出现在多段里 —— 每一档是一个待办不是一次分类。
      //   去重会让第二个待办静默消失(既不在手、又没恢复路径 —— 那是两件事)。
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

  // 镜头徽标上的数 = **有缺口的原子条数**(不是缺口条数)——
  // 徽标回答"有几张牌要处理",不回答"一共有多少个待办格子"。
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

        {findings.length > 0 && <FindingsBand findings={findings} />}

        {/*
          镜头是这张表的主导航,必须在异常长列表之前。升级后异常达到两位数时,
          把镜头放在列表后面会让四个 axis 的首屏完全一样,人也得滚过所有告警
          才能切视角 —— 等于把新增的「能用什么」藏起来。
        */}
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

        {alerts.length > 0 && (
          <AlertsBand
            alerts={alerts}
            onSelect={(row) => onOpenObject({ kind: "infra", id: row.name })}
          />
        )}

        {group === "backing" ? (
          <BackingTable rows={backing} onSelect={(row) => onOpenObject({ kind: "infra", id: row.name })} />
        ) : sections.length === 0 ? (
          // 缺口镜头下的"空"是**好消息**,不是"没搜到" —— 两者用同一句话会把喜讯读成故障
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
 * 运行时异常仍然 exception-first,但默认压成一行摘要。
 *
 * 系统升级后异常数可能瞬间到两位数;全部展开会把真正用于排查的镜头和表格推到
 * 多屏以后。摘要保留“这里有事”的优先级,展开后仍提供逐条波及面与对象入口。
 */
function AlertsBand({
  alerts,
  onSelect,
}: {
  alerts: ReturnType<typeof exceptions>;
  onSelect: (row: InfraRow) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <section className="grid gap-2">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="oc-surface flex items-center gap-2.5 px-3 py-2 text-left"
      >
        <span className="oc-eyebrow flex-none">需要你处理</span>
        <span className="mono flex-none" style={{ color: "var(--warn)" }}>
          {alerts.length}
        </span>
        <span className="min-w-0 flex-1 truncate text-xs" style={{ color: "var(--muted)" }}>
          运行态故障、承重能力缺位或无人监看 —— 展开后按波及面决定先修哪个
        </span>
        <span className="flex-none text-xs" style={{ color: "var(--muted)" }} aria-hidden>
          {open ? "收起" : "展开"}
        </span>
      </button>
      {open && alerts.map(({ row, severity }) => (
        <button
          key={`${row.bucket}:${row.name}`}
          type="button"
          onClick={() => onSelect(row)}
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
          {/* 波及面不参与截断:它是决定先修哪个的那个数。 */}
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
  );
}

/**
 * 声明层的结构性问题。**与异常带刻意分开、且默认折叠。**
 *
 * 判据是"去哪儿修":异常带里的红是**服务**有病(去重启 / 看日志),
 * 这里的是**声明**有病(去改 `substrate/machines/adapters/declaration_data/core/*.yaml`)。两类混在一条带里,
 * 人得先分辨才能行动 —— 那道分辨本该由界面替他做完。
 *
 * 默认折叠的理由:它们是**慢变量**(断引用不会自己变好也不会突然变坏),
 * 与 doctor 的红并列会抢注意力,而注意力是这块面板唯一的稀缺资源。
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
          这些不是服务坏了,是 substrate/machines/adapters/declaration_data/core/ 的声明本身对不上 —— 去改 YAML,不是去重启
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
 * 第四镜头「我的手现在实际能用什么」。
 *
 * 本视图的题目是「我能调动什么」(ADR-0065),但前三个镜头都用**组件**回答,
 * 而创始人真正调动的是**能力**。桥是 `backed_by` 边:一条 `transport: http` 的能力
 * 必然对应一个 infra 对象,它挂了这个能力就**静默失能** —— 而 roster / catalog
 * 都答不了这一面,它们只说 bind 了什么。
 *
 * 刻意只有三列:能力 / 后端 / 后端状态。这里不重复"层""桶"那些 —— 换镜头是为了
 * 换问题,把同一批列再铺一遍等于没换。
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
              <RouteLink route={{ v: "map", kind: "team", obj: `team-resource:${capability}` }}
                title="查看能力定义与绑定角色">{capability}</RouteLink>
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
  // 排序状态共用一个 URL 参数 —— 五个分段各自一套排序是在制造困惑
  const { sorted, state, toggle } = useSort(rows, INFRA_SORT, "sortInfra");

  return (
    <table className="oc-table oc-table-fixed">
      <thead>
        <tr>
          {/*
            列语义**固定**。原来第 3/4 列会随"按桶/按层"互换含义(域 ↔ 桶),
            切一下视角就得重读一遍表头 —— 认知成本直接翻倍,而省下的只是一列宽度。
            "域"移入抽屉:它不是扫视时要比的东西。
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
