import { DomainHeading, EmptyNotice } from "./DomainBits";
import { StockExpander } from "./StockExpander";
import type { TeamSummary } from "../types";

/**
 * 团队域(§7):契约里 TeamSummary 没有 attention 字段 —— 团队目前**没有异常概念**,
 * 故默认恒为"无需关注项",角色/部门是**存量**,一律进展开(不铺首屏、不进导航徽标)。
 *
 * 要让团队也能冒头,得先在 read-model 里加 attention —— 那是**契约变更**,须回私域对齐,
 * 不在本仓自作主张。
 */
export function TeamDomain({ team }: { team: TeamSummary }) {
  return (
    <section className="grid gap-3">
      <DomainHeading title="团队" hint="默认只显示需要你的;存量进展开" />
      <EmptyNotice text="无需关注项" />

      <StockExpander label="查看团队存量 · 角色" count={team.roles}>
        <div className="grid max-w-[980px] gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {team.divisions.map((d) => (
            <div
              key={d.key}
              className="flex items-center justify-between gap-3 rounded-[10px] border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
            >
              <span style={{ color: "var(--ink-dim)" }}>{d.label}</span>
              <span className="mono text-xs" style={{ color: "var(--muted)" }}>
                {d.key} · {d.count}
              </span>
            </div>
          ))}
        </div>
      </StockExpander>
    </section>
  );
}
