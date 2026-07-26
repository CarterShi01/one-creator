import { useEffect, useMemo, useState } from "react";
import { TopBar } from "./TopBar";
import { LeftRail } from "./LeftRail";
import { MessageDeck } from "./MessageDeck";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";
import { InfraDomain } from "./InfraDomain";
import { OnboardingDomain } from "./OnboardingDomain";
import { ShellError, ShellSkeleton } from "./ShellStates";
import { CommandPalette } from "./CommandPalette";
import { IntentComposer, type ComposerDraft } from "./IntentComposer";
import { deriveDomainAttention } from "../attention";
import { useSnapshot } from "../useSnapshot";
import { type NavKey } from "../nav";

/**
 * CockpitShell:CSS grid 外壳,顶栏 + 左栏(214px)+ 主区。
 * 契约:one-creator docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §4。
 *
 * M6 起数据来自 `GET /api/cockpit`(离线开发走 fixture,见 useSnapshot)。
 */
export function Shell({
  user,
  loginBypass,
  onLogout,
}: {
  user: string | null;
  loginBypass: boolean;
  onLogout: () => void;
}) {
  const [theme, setTheme] = useState<"dark" | "light" | null>(null);
  const [active, setActive] = useState<NavKey>("home");
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [composer, setComposer] = useState<ComposerDraft | null>(null);
  const { status, snapshot, error, reload, offline } = useSnapshot();

  const attention = useMemo(
    () => (snapshot ? deriveDomainAttention(snapshot) : null),
    [snapshot],
  );

  // 意图撰写器要选"写到哪个项目的记忆",项目清单只有快照里有
  const projectOptions = useMemo(
    () =>
      (snapshot?.projects ?? [])
        .flatMap((g) => g.projects)
        .map((p) => ({ slug: p.slug, title: p.title })),
    [snapshot],
  );

  useEffect(() => {
    if (theme) document.documentElement.setAttribute("data-theme", theme);
    else document.documentElement.removeAttribute("data-theme");
  }, [theme]);

  // ⌘K / Ctrl+K 召唤 palette(它不常驻 —— bot 不占带宽,只在被叫时出现)
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  if (status === "loading") return <ShellSkeleton />;
  // 从没拿到过快照才整屏报错;拿到过就继续显示旧的 + 顶栏的过期提示(§6)
  if (!snapshot || !attention) return <ShellError message={error ?? "未知错误"} onRetry={reload} />;

  return (
    // h-screen 而非 min-h-screen:外壳必须**被视口钉死**,主区才会内部滚动。
    // 用 min-h 的话外壳会被内容撑高、整页跟着滚,于是 sticky 的左栏只覆盖第一屏,
    // 往下一滚就露出页面底色 —— 那道白到灰的断口正是"排版碎了"的观感来源。
    <div className="grid h-screen grid-rows-[auto_minmax(0,1fr)] overflow-hidden">
      <TopBar
        snapshot={snapshot}
        theme={theme}
        offline={offline}
        staleError={status === "error" ? error : null}
        user={user}
        loginBypass={loginBypass}
        onLogout={onLogout}
        onToggleTheme={() =>
          setTheme((t) => {
            // t 为 null = 跟随系统;首次点击要翻到系统的**反面**,否则看起来像没反应
            const effective =
              t ?? (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
            return effective === "light" ? "dark" : "light";
          })
        }
        onOpenPalette={() => setPaletteOpen(true)}
      />
      <div className="oc-layout">
        <LeftRail active={active} onSelect={setActive} attention={attention} />
        <main className="oc-main min-w-0 overflow-auto">
          {active === "home" && (
            <MessageDeck
              messages={snapshot.messages}
              keyboard={!paletteOpen && composer === null}
              onNote={(m) =>
                setComposer({
                  target: "memory",
                  slug: m.origin?.slug,
                  title: m.summary.slice(0, 80),
                })
              }
            />
          )}
          {active === "projects" && <ProjectDomain groups={snapshot.projects} />}
          {active === "team" && (
            <TeamDomain
              team={snapshot.team}
              onNote={(title) => setComposer({ target: "team", title })}
            />
          )}
          {active === "infra" && <InfraDomain groups={snapshot.infra} />}
          {active === "onboarding" && <OnboardingDomain />}
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={setActive}
        onCompose={() => {
          setPaletteOpen(false);
          setComposer({ target: "memory" });
        }}
      />

      <IntentComposer
        open={composer !== null}
        draft={composer}
        projects={projectOptions}
        onClose={() => setComposer(null)}
      />
    </div>
  );
}
