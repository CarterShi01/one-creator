import { DomainHeading, EmptyNotice } from "./DomainBits";
import { StockExpander } from "./StockExpander";
import { TeamPortalView } from "./team/TeamPortalView";
import type { TeamSummary } from "../types";

/**
 * 团队域(ADR-0065 的问句:**我用什么本事?**)。
 *
 * 快照带 `portal` 时渲染资源门户(`docs/design/team-portal-ui.md` 的四镜头落地);
 * 不带时降级回原来的存量视图 —— 不造数据、不拿空壳冒充门户。
 */
export function TeamDomain({ team, onNote }: { team: TeamSummary; onNote?: (title: string) => void }) {
  const portal = team.portal;

  if (!portal) {
    return (
      <section className="grid gap-3">
        <DomainHeading title="团队" hint="默认只显示需要你的;存量进展开" />
        <EmptyNotice text="资源门户数据未接(dumper 未产出 team.portal)—— 先看存量" />

        <StockExpander label="查看团队存量 · 角色" count={team.roles}>
          <div className="grid max-w-[980px] gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {team.divisions.map((d) => (
              <div key={d.key} className="oc-surface flex items-center justify-between gap-3 px-3 py-2">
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

  const kinds = portal.stats.by_kind.map((k) => `${k.kind} ${k.count}`).join(" · ");

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="团队 · 资源管理器" hint="资源是一等公民,角色是消费者" />

      <div className="oc-statstrip">
        <Stat label="角色" value={portal.stats.roles} />
        <Stat label="资源" value={portal.stats.resources} note={kinds} />
        <Stat label="来源" value={portal.stats.marketplaces} note="marketplace" />
        <Stat label="待收拾" value={portal.health.length} note="孤儿 / 描述过薄" tone={portal.health.length > 0} />
      </div>

      <TeamPortalView portal={portal} onNote={onNote} />
    </section>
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
