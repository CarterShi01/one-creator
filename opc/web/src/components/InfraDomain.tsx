import { Chip, DomainHeading, EmptyNotice } from "./DomainBits";
import { StockExpander } from "./StockExpander";
import type { InfraCapability, InfraGroup } from "../types";

/**
 * 基建域(§7):每个 InfraGroup 默认只渲染 `health==="red"` 的 items(异常优先),
 * 其余存量进该类"查看存量(N)→"。
 *
 * **偏离 brief §7 字面一处(创始人 2026-07-26 裁决)**:原文写"默认只渲染
 * `health==="red" || critical`",但 system.yaml 里承重(critical)机制有 13 条,照字面会在
 * 基建域首屏铺 13 张**健康的**承重卡 —— 这与同一节的"第一屏主条目 ≤ ~7±2"和法则
 * "绝不铺库存"直接打架。取"异常优先"的本意:**只有红的才是需要你的**;承重但健康的
 * 属存量,进折叠(承重身份仍以「承重」chip 呈现,红时按 critical severity 驱动域徽标)。
 *
 * 每个能力原子渲染 §3 的两组同构字段:
 *   说明书(静态)   layer · domain · declared_in · recover_how
 *   管理指标(存量)  presence · health · critical · freshness
 * 机制类按 domain(调度·编排 / 知识·存储 / 接入·IO / 路由·调用 …)二级分组。
 */
export function InfraDomain({ groups }: { groups: InfraGroup[] }) {
  return (
    <section className="grid gap-5">
      <DomainHeading title="基础设施" hint="能力注册表 · 异常优先,存量进展开" />

      {groups.map((g) => {
        const priority = g.items.filter((i) => i.health === "red");
        const rest = g.items.filter((i) => i.health !== "red");

        return (
          <div key={g.category} className="grid gap-2">
            <h2 className="m-0 text-[15px]" style={{ color: "var(--ink-dim)" }}>
              {g.category}
            </h2>

            {priority.length === 0 ? (
              <EmptyNotice text="无需关注项" />
            ) : (
              <CapabilityList items={priority} />
            )}

            <StockExpander label="查看存量" count={rest.length}>
              <CapabilityList items={rest} />
            </StockExpander>
          </div>
        );
      })}
    </section>
  );
}

function CapabilityList({ items }: { items: InfraCapability[] }) {
  const byDomain = new Map<string, InfraCapability[]>();
  for (const item of items) {
    const key = item.domain ?? "";
    if (!byDomain.has(key)) byDomain.set(key, []);
    byDomain.get(key)!.push(item);
  }

  return (
    <div className="grid max-w-[980px] gap-2.5">
      {[...byDomain.entries()].map(([domain, rows]) => (
        <div key={domain} className="grid gap-2">
          {domain && (
            <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
              {domain}
            </span>
          )}
          <div className="grid gap-2 md:grid-cols-2">
            {rows.map((item) => (
              <CapabilityTile key={item.name} item={item} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

const HEALTH_TONE = {
  ok: { label: "ok", color: "var(--ok)" },
  red: { label: "red", color: "var(--crit)" },
  skip: { label: "skip", color: "var(--muted)" },
} as const;

function CapabilityTile({ item }: { item: InfraCapability }) {
  const health = HEALTH_TONE[item.health];

  return (
    <article
      className="rounded-[10px] border p-[13px]"
      style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
    >
      <div className="flex items-center gap-2">
        <span
          aria-hidden
          className="h-[7px] w-[7px] flex-none rounded-full"
          style={{ background: health.color }}
        />
        <span className="mono min-w-0 flex-1 truncate font-semibold" style={{ color: "var(--ink)" }}>
          {item.name}
        </span>
        <span className="text-[11px] uppercase" style={{ color: health.color }}>
          {health.label}
        </span>
      </div>

      {/* 管理指标(存量) */}
      <div className="mt-2 flex flex-wrap gap-1.5 text-xs" style={{ color: "var(--muted)" }}>
        <Chip>{item.presence ? "在手上" : "未落实"}</Chip>
        {item.critical && <Chip>承重</Chip>}
        {item.freshness && <Chip>新鲜度 {item.freshness}</Chip>}
      </div>

      {/* 说明书(静态) */}
      <dl className="mt-2 grid gap-0.5 text-xs" style={{ color: "var(--muted)" }}>
        <Field label="layer" value={item.layer} />
        {item.declared_in && <Field label="声明于" value={item.declared_in} mono />}
        {item.recover_how && <Field label="怎么恢复" value={item.recover_how} />}
      </dl>
    </article>
  );
}

function Field({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex min-w-0 gap-2">
      <dt className="flex-none" style={{ color: "var(--muted)" }}>
        {label}
      </dt>
      <dd className={`m-0 min-w-0 truncate${mono ? " mono" : ""}`} style={{ color: "var(--ink-dim)" }} title={value}>
        {value}
      </dd>
    </div>
  );
}
