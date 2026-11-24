import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { F10SettingsAdmission } from "@/floorplans";
import { IdentityBand } from "@/ui";
import { chooseTheme, resolveTheme, THEMES, useAppearance, writeAppearance, type ThemeId } from "@/design/appearance";
import "./appearance-surface.css";

function systemDark(): boolean {
  try { return window.matchMedia("(prefers-color-scheme: dark)").matches; } catch { return false; }
}

/** A small drawing of the shell in one palette; the card carries the palette itself. */
function ThemePreview({ id }: { readonly id: ThemeId }) {
  return <span className="oc-theme-preview" data-oc-theme={id} aria-hidden>
    <span className="oc-theme-preview__nav" />
    <span className="oc-theme-preview__main"><b /><i /><i /><i data-short /><em /></span>
    <span className="oc-theme-preview__rail" />
  </span>;
}

/** 系统 › 设置 › 外观: the palette of this device. */
export function AppearanceSurface({ navigation, canonicalHref }: { readonly navigation: ReactNode; readonly canonicalHref: string }) {
  const appearance = useAppearance();
  const current = resolveTheme(appearance, systemDark());
  const cards = useRef<(HTMLButtonElement | null)[]>([]);
  const choose = (id: ThemeId) => writeAppearance(chooseTheme(appearance, id));
  const onKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : event.key === "ArrowLeft" || event.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = (index + step + THEMES.length) % THEMES.length;
    choose(THEMES[next]!.id);
    cards.current[next]?.focus();
  };
  const primary = <section className="oc-appearance" aria-label="外观">
      <div className="oc-appearance__row">
        <div className="oc-appearance__label">
          <strong id="oc-appearance-theme">色调</strong>
          <span>也可以按 Ctrl K，输入「色调」直接切换。</span>
        </div>
        <div className="oc-appearance__themes" role="radiogroup" aria-labelledby="oc-appearance-theme">
          {THEMES.map((theme, index) => {
            const checked = theme.id === current;
            return <button key={theme.id} ref={(element) => { cards.current[index] = element; }} type="button" role="radio"
              aria-checked={checked} tabIndex={checked ? 0 : -1} className="oc-theme-card" data-theme-option={theme.id}
              onClick={() => choose(theme.id)} onKeyDown={(event) => onKey(event, index)}>
              <ThemePreview id={theme.id} />
              <span className="oc-theme-card__name"><span className="oc-theme-card__radio" aria-hidden />{theme.label}
                {theme.id === "paper" ? <small>默认</small> : null}</span>
            </button>;
          })}
        </div>
      </div>
      <div className="oc-appearance__row">
        <div className="oc-appearance__label">
          <strong id="oc-appearance-follow">跟随系统明暗</strong>
          <span>系统切到深色时，自动换成「夜间」选的色调。</span>
        </div>
        <div className="oc-appearance__controls">
          <button type="button" role="switch" className="oc-switch" aria-checked={appearance.followSystem} aria-labelledby="oc-appearance-follow"
            onClick={() => writeAppearance({ ...appearance, followSystem: !appearance.followSystem, theme: current })} />
          {appearance.followSystem ? <>
            <label className="oc-appearance__select">白天
              <select value={appearance.light} onChange={(event) => writeAppearance({ ...appearance, light: event.target.value as "paper" | "cool" })}>
                {THEMES.filter((theme) => theme.scheme === "light").map((theme) => <option key={theme.id} value={theme.id}>{theme.label}</option>)}
              </select>
            </label>
            <label className="oc-appearance__select">夜间
              <select value={appearance.dark} onChange={(event) => writeAppearance({ ...appearance, dark: event.target.value as "ink" | "abyss" })}>
                {THEMES.filter((theme) => theme.scheme === "dark").map((theme) => <option key={theme.id} value={theme.id}>{theme.label}</option>)}
              </select>
            </label>
          </> : null}
        </div>
      </div>
    </section>;
  return <F10SettingsAdmission label="外观" route={{ canonicalHref, restorationKey: "appearance-title" }}
    identity={<IdentityBand title="外观" meta={<span>只影响这台设备上的显示</span>} />}
    tertiaryNavigation={navigation} primary={primary} />;
}
