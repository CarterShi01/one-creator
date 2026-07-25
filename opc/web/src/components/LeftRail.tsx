export type DomainKey = "projects" | "team" | "infra";
export type NavKey = "home" | DomainKey;

const DOMAINS: { key: DomainKey; label: string }[] = [
  { key: "projects", label: "项目" },
  { key: "team", label: "团队" },
  { key: "infra", label: "基础设施" },
];

/**
 * 左栏两区(spec §2):第一区只有首页·消息(强调、默认选中);分隔"真相域";
 * 第二区项目/团队/基建。域导航项徽标只在有异常时挂(§7)——M0 无数据,故不渲染徽标。
 */
export function LeftRail({
  active,
  onSelect,
}: {
  active: NavKey;
  onSelect: (key: NavKey) => void;
}) {
  return (
    <nav className="border-r p-2.5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
      <button
        type="button"
        onClick={() => onSelect("home")}
        className="mb-3 flex min-h-[38px] w-full items-center gap-2 rounded-lg px-2 text-left font-medium"
        style={{
          background: active === "home" ? "var(--accent-ghost)" : "transparent",
          color: active === "home" ? "var(--ink)" : "var(--ink-dim)",
        }}
      >
        首页 · 消息
      </button>

      <div
        className="my-2 flex items-center gap-2 px-2 text-[11px] font-bold tracking-wide uppercase"
        style={{ color: "var(--muted)" }}
      >
        <span>真相域</span>
        <span className="h-px flex-1" style={{ background: "var(--line)" }} />
      </div>

      <div className="grid gap-1">
        {DOMAINS.map((d) => (
          <button
            key={d.key}
            type="button"
            onClick={() => onSelect(d.key)}
            className="flex min-h-[38px] w-full items-center gap-2 rounded-lg px-2 text-left"
            style={{
              background: active === d.key ? "var(--accent-ghost)" : "transparent",
              color: active === d.key ? "var(--ink)" : "var(--ink-dim)",
            }}
          >
            {d.label}
          </button>
        ))}
      </div>
    </nav>
  );
}
