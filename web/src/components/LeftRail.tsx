import { ExceptionBadge } from "./ExceptionBadge";
import { DOMAINS, GUIDES, type DomainKey, type NavKey } from "../nav";
import type { DomainAttention } from "../attention";

/**
 * 左栏三区(spec §2 + 接入页):第一区只有首页·消息(强调、默认选中);分隔"真相域";
 * 第二区项目/团队/基建;分隔"上手";第三区接入。
 *
 * 域导航项徽标**只在有异常时**挂(§7)—— 无异常不挂任何数,更不显示"我有 N 个"这类库存计数。
 * 接入页**永远不挂徂标**:它不是真相域,没有"需要你处理"这件事。
 */
export function LeftRail({
  active,
  onSelect,
  attention,
}: {
  active: NavKey;
  onSelect: (key: NavKey) => void;
  attention: Record<DomainKey, DomainAttention | null>;
}) {
  return (
    <nav
      className="oc-rail px-2.5 py-3.5"
      style={{ borderColor: "var(--line)", background: "var(--panel)" }}
      aria-label="主导航"
    >
      <button
        type="button"
        onClick={() => onSelect("home")}
        aria-current={active === "home" ? "page" : undefined}
        className="mb-3.5 flex min-h-[38px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left"
        style={{
          background: active === "home" ? "var(--accent-ghost)" : "transparent",
          color: active === "home" ? "var(--ink)" : "var(--ink-dim)",
        }}
      >
        <Marker active={active === "home"} />
        <span className="flex-1 truncate font-bold">首页 · 消息</span>
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          现在看什么
        </span>
      </button>

      <div className="mx-2 mt-3 mb-2 flex items-center gap-2">
        <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
          真相域
        </span>
        <span className="h-px flex-1" style={{ background: "var(--line)" }} />
      </div>
      <div className="oc-rail-stack grid gap-[3px]">
        {DOMAINS.map((d) => {
          const att = attention[d.key];
          return (
            <button
              key={d.key}
              type="button"
              onClick={() => onSelect(d.key)}
              aria-current={active === d.key ? "page" : undefined}
              className="flex min-h-[38px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left"
              style={{
                background: active === d.key ? "var(--accent-ghost)" : "transparent",
                color: active === d.key ? "var(--ink)" : "var(--ink-dim)",
              }}
            >
              <Marker active={active === d.key} />
              <span className="flex-1 truncate font-bold">{d.label}</span>
              {att && (
                <ExceptionBadge
                  severity={att.severity}
                  count={att.count}
                  label={`${att.count} 条${d.label}关注项`}
                />
              )}
            </button>
          );
        })}
      </div>

      <div className="mx-2 mt-3 mb-2 flex items-center gap-2">
        <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
          上手
        </span>
        <span className="h-px flex-1" style={{ background: "var(--line)" }} />
      </div>

      <div className="oc-rail-stack grid gap-[3px]">
        {GUIDES.map((g) => (
          <button
            key={g.key}
            type="button"
            onClick={() => onSelect(g.key)}
            aria-current={active === g.key ? "page" : undefined}
            className="flex min-h-[38px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left"
            style={{
              background: active === g.key ? "var(--accent-ghost)" : "transparent",
              color: active === g.key ? "var(--ink)" : "var(--ink-dim)",
            }}
          >
            <Marker active={active === g.key} />
            <span className="flex-1 truncate font-bold">{g.label}</span>
            <span className="text-[11px]" style={{ color: "var(--muted)" }}>
              {g.hint}
            </span>
          </button>
        ))}
      </div>
    </nav>
  );
}

function Marker({ active }: { active: boolean }) {
  return (
    <span
      className="h-[7px] w-[7px] flex-none rounded-[2px]"
      style={
        active
          ? { background: "var(--accent)", boxShadow: "0 0 0 4px var(--accent-ghost)" }
          : { background: "var(--line2)" }
      }
    />
  );
}
