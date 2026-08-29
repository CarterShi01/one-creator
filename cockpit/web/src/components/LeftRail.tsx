import { useEffect, useRef, useState } from "react";
import { Activity, Ellipsis, Inbox, LogOut, Map, ShieldAlert, type LucideIcon } from "lucide-react";
import { ExceptionBadge } from "./ExceptionBadge";
import { DOMAINS, EDGE, FLOW, GUIDES, LORE, STORE, ACT, RUNTIME, type DomainKey, type NavKey } from "../nav";
import type { DomainAttention } from "../attention";
import type { SpacePage } from "../../../contract/experience";
import type { ResourceObjectRef } from "../resource-object";
import { ResourceTree } from "./ResourceTree";

/**
 * The left column: a brand mark, a column of navigation items, and a
 * bottom account area, with groups separated only by a hairline rule and
 * no group headings.
 *
 * Each item used to carry an explanatory subtitle, and a group header sat
 * above each section. That directly copied design-document phrasing into
 * the product: a doc needs to explain why something is grouped this way, a
 * product does not — a navigation item is a noun, and clicking it reveals
 * what's inside; something looked at many times a day should not be
 * re-explained every single time.
 *
 * Two things a professional console always has, missing here before:
 * icons — the column used to have names but no icons, leaving a narrow
 * rail mostly whitespace with no visual anchor to scan by; and a bottom
 * account area — who's logged in, whether this deployment has login
 * enabled, how to sign out used to be crammed into the top bar's corner,
 * mixed in with freshness and unreachable-source indicators. Identity is a
 * standing, slow-changing variable and deserves its own fixed place.
 *
 * Badge semantics are unchanged: shown only on an exception, never on the
 * onboarding page.
 */
export function LeftRail({
  active,
  mapKind,
  onSelect,
  onSelectDomain,
  onSelectGroup,
  onSelectObject,
  attention,
  page,
  selectedObject,
  user,
  loginBypass,
  onLogout,
}: {
  active: NavKey;
  mapKind: DomainKey;
  onSelect: (key: NavKey) => void;
  onSelectDomain: (key: DomainKey) => void;
  onSelectGroup: (domain: DomainKey, group: string) => void;
  onSelectObject: (ref: ResourceObjectRef) => void;
  attention: Record<DomainKey, DomainAttention | null>;
  page: SpacePage | null;
  selectedObject: ResourceObjectRef | null;
  user: string | null;
  loginBypass: boolean;
  onLogout: () => void;
}) {
  const [mobileMoreOpen, setMobileMoreOpen] = useState(false);
  const mobileNavRef = useRef<HTMLDivElement>(null);
  const mobileMoreTriggerRef = useRef<HTMLButtonElement>(null);
  const mobileMoreMenuRef = useRef<HTMLDivElement>(null);
  const activeDomain = active === "map"
    ? mapKind
    : DOMAINS.some((domain) => domain.key === active)
      ? active as DomainKey
      : null;
  const mobileMoreActive = ["map", "goals", "projects", "team", "infra", "cron", "desk", "memory", "notebook", "onboarding", "storage"].includes(active);

  useEffect(() => {
    if (!mobileMoreOpen) return;
    mobileMoreMenuRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
    const closeOnOutsidePress = (event: PointerEvent) => {
      if (!mobileNavRef.current?.contains(event.target as Node)) setMobileMoreOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMobileMoreOpen(false);
      mobileMoreTriggerRef.current?.focus();
    };
    document.addEventListener("pointerdown", closeOnOutsidePress);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsidePress);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [mobileMoreOpen]);

  const selectMobilePage = (key: NavKey) => {
    setMobileMoreOpen(false);
    onSelect(key);
  };

  const selectMobileSpace = () => {
    setMobileMoreOpen(false);
    onSelectDomain(mapKind);
  };

  return (
    <nav className="oc-rail" aria-label="主导航">
      <div className="oc-brand">
        <span className="oc-brand-mark" aria-hidden />
        <span className="oc-brand-name">Cockpit</span>
      </div>

      <div className="oc-rail-stack">
        {EDGE.map((item) => (
          <RailItem
            key={item.key}
            label={item.label}
            Icon={item.Icon}
            active={active === item.key}
            onSelect={() => onSelect(item.key)}
          />
        ))}
      </div>

      {/*
        the second section — the boundary with the first is "does this need
        me right now": the entries above need me (the system talking to me,
        me talking to the system), these are things already in motion that
        I'm only checking in on. This visual separation makes that boundary
        visible.
      */}
      <div className="oc-rail-stack">
        {FLOW.filter((item) => item.key === "runs").map((item) => (
          <RailItem
            key={item.key}
            label={item.label}
            Icon={item.Icon}
            active={active === item.key || (item.key === "runs" && (active === "workitem" || active === "run"))}
            onSelect={() => onSelect(item.key)}
          />
        ))}
        <RailItem
          label={RUNTIME.label}
          Icon={RUNTIME.Icon}
          active={active === RUNTIME.key}
          onSelect={() => onSelect(RUNTIME.key)}
        />
        <RailItem
          label="空间"
          Icon={Map}
          active={activeDomain !== null}
          onSelect={() => onSelectDomain(mapKind)}
          attention={activeDomain ? attention[activeDomain] : null}
        />
      </div>

      <hr className="oc-rail-sep" />

      {activeDomain && page && (
        <ResourceTree
          page={page}
          activeDomain={activeDomain}
          selectedObject={selectedObject}
          attention={attention}
          onSelectDomain={onSelectDomain}
          onSelectGroup={onSelectGroup}
          onSelectObject={onSelectObject}
        />
      )}

      <div className="oc-rail-stack">
        {FLOW.filter((item) => item.key === "cron").map((item) => (
          <RailItem key={item.key} label={item.label} Icon={item.Icon}
            active={active === item.key} onSelect={() => onSelect(item.key)} />
        ))}
        {/* central storage leads this block: it is neither a conclusion nor a
            path, it is where bytes live, and it gets opened in the middle of
            work rather than consulted after it */}
        {STORE.map((g) => (
          <RailItem
            key={g.key}
            label={g.label}
            Icon={g.Icon}
            active={active === g.key}
            onSelect={() => onSelect(g.key)}
          />
        ))}
        {/* notebook and onboarding share a section: both never carry an
            exception, so neither belongs in the truth domains. Notebook
            comes first — it's a prior that might be checked daily, while
            onboarding is a one-time path. */}
        {LORE.filter((g) => g.key === "memory").map((g) => (
          <RailItem
            key={g.key}
            label={g.label}
            Icon={g.Icon}
            active={active === "memory" || active === "notebook"}
            onSelect={() => onSelect(g.key)}
          />
        ))}
        {GUIDES.map((g) => (
          <RailItem
            key={g.key}
            label={g.label}
            Icon={g.Icon}
            active={active === "onboarding" || active === "storage"}
            onSelect={() => onSelect(g.key)}
          />
        ))}
      </div>

      {/* the account area is pushed to the bottom of the column (on a
          narrow screen the rail becomes a horizontal bar, and this
          follows to the far right) */}
      <div className="oc-rail-foot">
        {loginBypass && (
          <span
            className="oc-rail-warn"
            title="OC_LOGIN_BYPASS=1:登录鉴权已关闭(测试环境专用)。公网部署必须拿掉。"
          >
            <ShieldAlert size={13} aria-hidden className="flex-none" />
            <span className="truncate">免登录</span>
          </span>
        )}

        {/* a null user means login isn't enabled on this deployment (local
            development, or a token-only gate), so a sign-out button that
            can't actually sign anyone out shouldn't appear */}
        {user && (
          <div className="oc-rail-user">
            <span className="oc-rail-avatar" aria-hidden>
              {user.slice(0, 1).toUpperCase()}
            </span>
            <span className="min-w-0 flex-1 truncate" title={`已登录:${user}`}>
              {user}
            </span>
            <button
              type="button"
              onClick={onLogout}
              className="oc-icon-btn grid flex-none place-items-center"
              title="退出登录"
              aria-label="退出登录"
            >
              <LogOut size={13} aria-hidden />
            </button>
          </div>
        )}
      </div>

      <div ref={mobileNavRef} className="oc-mobile-nav" role="navigation" aria-label="手机导航">
        <RailItem label="今日" Icon={Inbox} active={active === "home"} onSelect={() => selectMobilePage("home")} />
        <RailItem label={ACT.label} Icon={ACT.Icon} active={active === ACT.key} onSelect={() => selectMobilePage(ACT.key)} />
        <RailItem
          label="工作"
          Icon={Activity}
          active={["runs", "workitem", "run"].includes(active)}
          onSelect={() => selectMobilePage("runs")}
        />
        <RailItem
          label={RUNTIME.label}
          Icon={RUNTIME.Icon}
          active={active === RUNTIME.key}
          onSelect={() => selectMobilePage(RUNTIME.key)}
        />
        <button
          ref={mobileMoreTriggerRef}
          type="button"
          className="oc-rail-item"
          aria-current={mobileMoreActive ? "page" : undefined}
          aria-haspopup="menu"
          aria-expanded={mobileMoreOpen}
          onClick={() => setMobileMoreOpen((open) => !open)}
        >
          <Ellipsis size={16} strokeWidth={1.75} aria-hidden className="flex-none" />
          <span className="truncate">更多</span>
        </button>
        {mobileMoreOpen && (
          <div ref={mobileMoreMenuRef} className="oc-mobile-more" role="menu" aria-label="更多页面">
            <MobileMoreItem
              label="空间"
              Icon={Map}
              active={active === "map" || DOMAINS.some((domain) => domain.key === active)}
              onSelect={selectMobileSpace}
            />
            <MobileMoreItem
              label="自动化"
              Icon={FLOW[1].Icon}
              active={active === "cron"}
              onSelect={() => selectMobilePage("cron")}
            />
            <MobileMoreItem
              label="文件"
              Icon={STORE[0].Icon}
              active={active === "desk"}
              onSelect={() => selectMobilePage("desk")}
            />
            <MobileMoreItem
              label="知识"
              Icon={LORE[0].Icon}
              active={active === "memory" || active === "notebook"}
              onSelect={() => selectMobilePage("memory")}
            />
            <MobileMoreItem
              label="系统与设置"
              Icon={GUIDES[0].Icon}
              active={active === "onboarding" || active === "storage"}
              onSelect={() => selectMobilePage("onboarding")}
            />
            {user && (
              <>
                <div className="oc-mobile-more-sep" role="separator" />
                <p className="m-0 truncate px-2 py-1 text-[11px]" style={{ color: "var(--muted)" }} title={`已登录:${user}`}>
                  {user}
                </p>
                <MobileMoreItem
                  label="退出登录"
                  Icon={LogOut}
                  active={false}
                  onSelect={() => {
                    setMobileMoreOpen(false);
                    onLogout();
                  }}
                />
              </>
            )}
          </div>
        )}
      </div>
    </nav>
  );
}

function MobileMoreItem({
  label,
  Icon,
  active,
  onSelect,
}: {
  label: string;
  Icon: LucideIcon;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <button type="button" role="menuitem" aria-current={active ? "page" : undefined} onClick={onSelect}>
      <Icon size={16} strokeWidth={1.75} aria-hidden />
      <span>{label}</span>
    </button>
  );
}

function RailItem({
  label,
  Icon,
  active,
  onSelect,
  attention,
}: {
  label: string;
  Icon: LucideIcon;
  active: boolean;
  onSelect: () => void;
  attention?: DomainAttention | null;
}) {
  return (
    <button type="button" onClick={onSelect} aria-current={active ? "page" : undefined} className="oc-rail-item">
      {/* stroke width 1.75 rather than the default 2 — next to 13px text, a
          2px stroke icon would visually outweigh the text and invert the
          hierarchy */}
      <Icon size={15} strokeWidth={1.75} aria-hidden className="flex-none" />
      <span className="flex-1 truncate">{label}</span>
      {attention && (
        <ExceptionBadge
          severity={attention.severity}
          count={attention.count}
          label={`${attention.count} 条${label}关注项`}
        />
      )}
    </button>
  );
}
