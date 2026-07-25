import { useEffect, useState } from "react";
import { TopBar } from "./TopBar";
import { LeftRail, type NavKey } from "./LeftRail";

/**
 * CockpitShell(M0):CSS grid 外壳,顶栏 + 左栏(214px)+ 主区。
 * 契约:docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §4/§9(M0)。
 * 真实数据/组件在 M1(fixture)、M2(外壳静态)之后接入,这里只是空壳。
 */
export function Shell() {
  const [theme, setTheme] = useState<"dark" | "light" | null>(null);
  const [active, setActive] = useState<NavKey>("home");

  useEffect(() => {
    if (theme) document.documentElement.setAttribute("data-theme", theme);
    else document.documentElement.removeAttribute("data-theme");
  }, [theme]);

  return (
    <div className="grid min-h-screen grid-rows-[auto_minmax(0,1fr)]">
      <TopBar theme={theme} onToggleTheme={() => setTheme((t) => (t === "light" ? "dark" : "light"))} />
      <div className="grid min-h-0 grid-cols-[214px_minmax(0,1fr)]">
        <LeftRail active={active} onSelect={setActive} />
        <main className="min-w-0 overflow-auto p-4">
          <p className="mono text-sm" style={{ color: "var(--muted)" }}>
            {active} · 空壳(M0)—— 契约见 docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md
          </p>
        </main>
      </div>
    </div>
  );
}
