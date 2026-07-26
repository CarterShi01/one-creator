import { useEffect, useMemo, useState } from "react";
import { TopBar } from "./TopBar";
import { LeftRail } from "./LeftRail";
import { MessageDeck } from "./MessageDeck";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";
import { InfraDomain } from "./InfraDomain";
import { deriveDomainAttention } from "../attention";
import { fixture } from "../fixture";
import { type NavKey } from "../nav";

/**
 * CockpitShell:CSS grid 外壳,顶栏 + 左栏(214px)+ 主区。
 * 契约:one-creator docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §4。
 *
 * M2 消费 fixture(M6 换成 `GET /api/cockpit`);主区各域在 M3/M4 落。
 */
export function Shell() {
  const [theme, setTheme] = useState<"dark" | "light" | null>(null);
  const [active, setActive] = useState<NavKey>("home");

  const snapshot = fixture;
  const attention = useMemo(() => deriveDomainAttention(snapshot), [snapshot]);

  useEffect(() => {
    if (theme) document.documentElement.setAttribute("data-theme", theme);
    else document.documentElement.removeAttribute("data-theme");
  }, [theme]);

  return (
    <div className="grid min-h-screen grid-rows-[auto_minmax(0,1fr)]">
      <TopBar
        snapshot={snapshot}
        theme={theme}
        onToggleTheme={() =>
          setTheme((t) => {
            // t 为 null = 跟随系统;首次点击要翻到系统的**反面**,否则看起来像没反应
            const effective =
              t ?? (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
            return effective === "light" ? "dark" : "light";
          })
        }
        onOpenPalette={() => {
          /* M5:CommandPalette */
        }}
      />
      <div className="grid min-h-0 grid-cols-[214px_minmax(0,1fr)]">
        <LeftRail active={active} onSelect={setActive} attention={attention} />
        <main className="min-w-0 overflow-auto px-[18px] pt-4 pb-[30px]">
          {active === "home" && <MessageDeck messages={snapshot.messages} />}
          {active === "projects" && <ProjectDomain groups={snapshot.projects} />}
          {active === "team" && <TeamDomain team={snapshot.team} />}
          {active === "infra" && <InfraDomain groups={snapshot.infra} />}
        </main>
      </div>
    </div>
  );
}
