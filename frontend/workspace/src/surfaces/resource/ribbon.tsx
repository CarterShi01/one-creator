import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { OcAction } from "@oc/contract/actions";
import {
  actionCommandDetail, actionCommandId, actionIcon, actionKindOf, actionVariants, planRibbon, ribbonSentence, sentenceParts,
} from "@/query";
import type { ActionAvailability, ActionTarget, RibbonColumn, RibbonGroup, RibbonMeasure, RibbonPlan } from "@/query";
import { registerCommands } from "@/app/commands";
import { ChoiceMenu, HoverCard, Popover } from "@/ui/primitives";
import { ActionIcon } from "@/ui/enterprise";

/**
 * The action ribbon (resource-experience spec 9): one band, three rows tall,
 * like the Home tab of a word processor.
 *
 *   范围 | New | Use | Organize | Review |            view area
 *
 * The scope says what every button acts on. Each group shows its large actions
 * (icon above, name below) and then its small ones, three to a column. An Agent
 * action copies one sentence; a variant's ▾ opens the other ways of doing it.
 * The band keeps its height at every width and gives up width in the order of
 * `planRibbon`; a group that cannot show everything gets a small ▾ for the rest.
 */

/** What a click does: the action, and the way chosen when it has several. */
export interface RibbonPress { readonly ref: string; readonly variant?: string | undefined }

type Availability = Exclude<ActionAvailability, { state: "hidden" }>;

export interface RibbonScope {
  /** 「作用于」 or 「作用于 · 项目」. */
  readonly kicker: string;
  /** 「全部项目」 or the selected object's name. */
  readonly name: string;
  /** One line under the name, e.g. 「12 位成员 · 2 位候选」. */
  readonly meta?: string | undefined;
}

const SCOPE_FULL = 152, SCOPE_SLIM = 112, GROUP_CHROME = 17, GAP = 2;

// ---- hover card ---------------------------------------------------------------------

function Sentence({ text }: { readonly text: string }) {
  return <blockquote className="oc-ribbon-card__say">{sentenceParts(text).map((part, index) =>
    part.blank ? <mark key={index}>{part.text}</mark> : <span key={index}>{part.text}</span>)}</blockquote>;
}

function ActionCard({ action, target, availability }: {
  readonly action: OcAction; readonly target?: ActionTarget | undefined; readonly availability: Availability;
}) {
  const agent = actionKindOf(action) === "agent";
  const sentence = agent ? ribbonSentence(action, target) : "";
  const blanks = sentence.includes("＿");
  const batch = action.sentence.includes("{selection}");
  const parameterized = /\{(?!target\}|selection\})[a-z][a-z0-9_-]*\}/.test(action.sentence);
  const disabled = availability.state === "disabled";
  return <div className="oc-ribbon-card" data-disabled={disabled || undefined}>
    <strong>{action.title}<span className="oc-ribbon-pill" data-kind={agent ? "agent" : "direct"}>{agent ? "交给 Agent" : "直接执行"}</span></strong>
    {disabled ? <p>现在不能{action.title}：{availability.reason}</p> : action.hint ? <p>{action.hint}</p> : null}
    {sentence && !disabled && !batch ? <Sentence text={sentence} /> : null}
    <small>{disabled ? "满足条件后可用" : agent ? batch ? "点击复制所选项的完整指令" : parameterized ? "点击填写范围，再复制完整指令" : blanks ? "点击复制 · 粘贴后把 ＿ 补上" : "点击复制 · 粘贴到你的任意 Agent 里发送" : action.danger ? "点击后会先请你确认" : "点击直接执行"}</small>
  </div>;
}

// ---- one action -------------------------------------------------------------------------

type Size = "big" | "small";

function ActionButton({ action, availability, size, iconOnly, target, pressed, onRun, measuring = false }: {
  readonly action: OcAction; readonly availability: Availability; readonly size: Size; readonly iconOnly: boolean;
  readonly target?: ActionTarget | undefined; readonly pressed: RibbonPress | null;
  readonly onRun: (action: OcAction, variant?: string) => void; readonly measuring?: boolean;
}) {
  const kind = actionKindOf(action);
  const variants = actionVariants(action);
  const disabled = availability.state === "disabled";
  const isPressed = pressed?.ref === action.ref;
  const [menu, setMenu] = useState(false);
  const icon = <span className="oc-ribbon__icon" aria-hidden><ActionIcon name={actionIcon(action)} size={size === "big" ? 20 : 15} /></span>;
  const name = <span className="oc-ribbon__name">{action.title}</span>;
  const suffix = kind === "agent" ? <span className="oc-visually-hidden">（复制给 Agent）</span> : null;
  const run = () => { if (!disabled) onRun(action); };
  // Measuring copies carry no identity: selectors and the keyboard only ever find the real button.
  const common = {
    ...(measuring ? {} : { "data-ribbon-nav": "", "data-action": action.ref }), "data-kind": kind, "data-size": size,
    "data-danger": action.danger ? "true" : undefined, "data-icon-only": iconOnly ? "true" : undefined,
    "aria-disabled": disabled || undefined, tabIndex: -1,
  } as const;
  const card = <ActionCard action={action} target={target} availability={availability} />;
  const hover = (element: ReactNode) => measuring ? element : <HoverCard className="oc-ribbon-hover" content={card} label={`${action.title} 的说明`}>{element as never}</HoverCard>;

  if (!variants.length) {
    return hover(<button type="button" className="oc-ribbon__item" {...common} aria-pressed={isPressed}
      aria-label={iconOnly ? action.title : undefined} onClick={run}>{icon}{iconOnly ? null : name}{suffix}</button>);
  }
  // A split button: the main part does the default way, ▾ opens the others.
  const items = variants.map((variant, index) => ({ id: variant.name, label: variant.title, detail: variant.hint, ...(index === 0 ? { badge: "默认" } : {}) }));
  const caret = <button type="button" className="oc-ribbon__caret" data-ribbon-nav={measuring ? undefined : ""} data-size={size} tabIndex={-1}
    aria-haspopup="menu" aria-expanded={menu} aria-label={`${action.title}：选择做法`} data-open={menu || undefined}>
    {size === "big" && !iconOnly ? name : null}<ActionIcon name="chevron-down" size={11} /></button>;
  const footer = (id: string) => <Sentence text={ribbonSentence(action, target, id)} />;
  return <span className="oc-ribbon__split" data-size={size} data-kind={kind} data-open={menu || undefined}
    data-pressed={isPressed || undefined} data-icon-only={iconOnly ? "true" : undefined}>
    {hover(<button type="button" className="oc-ribbon__item" {...common} aria-pressed={isPressed}
      aria-label={size === "big" || iconOnly ? `${action.title}（默认做法）` : undefined} onClick={run}>
      {icon}{size === "small" && !iconOnly ? name : null}{suffix}</button>)}
    {measuring ? caret : <ChoiceMenu trigger={caret} items={items} label={`${action.title} 的做法`} footer={footer}
      open={menu} onOpenChange={setMenu} onChoose={(id) => onRun(action, id)} />}
  </span>;
}

// ---- a group -------------------------------------------------------------------------------

interface GroupProps {
  readonly group: RibbonGroup;
  readonly availability: ReadonlyMap<string, Availability>;
  readonly target?: ActionTarget | undefined;
  readonly pressed: RibbonPress | null;
  readonly onRun: (action: OcAction, variant?: string) => void;
}

/** Columns for a group drawn in full (a flyout, or before the first measure). */
function fullColumns(group: RibbonGroup): readonly RibbonColumn[] {
  const columns: RibbonColumn[] = [];
  const bigs = group.actions.filter((action) => action.prominent);
  const smalls = group.actions.filter((action) => !action.prominent);
  for (const action of bigs) columns.push({ kind: "big", ref: action.ref });
  for (let index = 0; index < smalls.length; index += 3) columns.push({ kind: "small", refs: smalls.slice(index, index + 3).map((action) => action.ref) });
  return columns;
}

function GroupBody({ group, columns, shrunk, directIcons, agentIcons, ...rest }: GroupProps & {
  readonly columns: RibbonPlan["groups"][number]["columns"]; readonly shrunk: boolean;
  readonly directIcons: boolean; readonly agentIcons: boolean;
}) {
  const byRef = new Map(group.actions.map((action) => [action.ref, action] as const));
  const button = (ref: string, size: Size) => {
    const action = byRef.get(ref);
    if (!action) return null;
    const iconOnly = size === "small" && (actionKindOf(action) === "direct" ? directIcons : agentIcons);
    return <ActionButton key={ref} action={action} availability={rest.availability.get(ref) ?? { state: "enabled" }} size={size}
      iconOnly={iconOnly} target={rest.target} pressed={rest.pressed} onRun={rest.onRun} />;
  };
  return <div className="oc-ribbon__body">{columns.map((column, index) => column.kind === "big"
    ? <div key={column.ref} className="oc-ribbon__column" data-column="big">{button(column.ref, shrunk ? "small" : "big")}</div>
    : <div key={`small-${index}`} className="oc-ribbon__column" data-column="small" data-count={column.refs.length}>
      {column.refs.map((ref) => button(ref, "small"))}</div>)}</div>;
}

function RibbonGroupView({ plan, ...props }: GroupProps & { readonly plan: RibbonPlan["groups"][number] | undefined; readonly directIcons: boolean; readonly agentIcons: boolean }) {
  const [more, setMore] = useState(false);
  const { group } = props;
  if (plan?.collapsed) {
    return <section className="oc-ribbon__group" data-group={group.group} data-collapsed="true" aria-label={group.label}>
      <Popover open={more} onOpenChange={setMore} label={`${group.label} 的操作`} className="oc-ribbon-flyout"
        anchor={<button type="button" className="oc-ribbon__group-button" data-ribbon-nav="" tabIndex={-1} aria-haspopup="dialog"
          aria-expanded={more} data-open={more || undefined} onClick={() => setMore(!more)}>
          <span className="oc-ribbon__stack" aria-hidden>{group.actions.slice(0, 3).map((action) =>
            <ActionIcon key={action.ref} name={actionIcon(action)} size={15} />)}</span>
          <span>{group.label}<ActionIcon name="chevron-down" size={10} /></span>
        </button>}>
        <div className="oc-ribbon-flyout__group" data-group={group.group}>
          <h5>{group.label}</h5>
          <GroupBody {...props} columns={fullColumns(group)} shrunk={false} directIcons={false} agentIcons={false} />
        </div>
      </Popover>
    </section>;
  }
  const columns = plan?.columns ?? fullColumns(group);
  const folded = new Set(plan?.folded ?? []);
  const rest = group.actions.filter((action) => folded.has(action.ref));
  return <section className="oc-ribbon__group" data-group={group.group} aria-label={group.label}>
    <GroupBody {...props} columns={columns} shrunk={plan?.shrunk ?? false} directIcons={props.directIcons} agentIcons={props.agentIcons} />
    <div className="oc-ribbon__caption" aria-hidden>{group.label}</div>
    {rest.length ? <Popover open={more} onOpenChange={setMore} label={`${group.label} 的更多操作`} className="oc-ribbon-flyout"
      anchor={<button type="button" className="oc-ribbon__more" data-ribbon-nav="" tabIndex={-1} aria-haspopup="dialog"
        aria-expanded={more} aria-label={`更多 ${group.label} 操作`} data-open={more || undefined} onClick={() => setMore(!more)}>
        <ActionIcon name="chevron-down" size={11} /></button>}>
      <div className="oc-ribbon-flyout__list">
        <h5>{group.label} 的更多操作</h5>
        {rest.map((action) => <ActionButton key={action.ref} action={action} availability={props.availability.get(action.ref) ?? { state: "enabled" }}
          size="small" iconOnly={false} target={props.target} pressed={props.pressed}
          onRun={(chosen, variant) => { setMore(false); props.onRun(chosen, variant); }} />)}
      </div>
    </Popover> : null}
  </section>;
}

// ---- measuring ------------------------------------------------------------------------------

/** Offscreen copies of every action in each size; read once per catalog and font load. */
function MeasureLayer({ groups, availability, onMeasured, version }: {
  readonly groups: readonly RibbonGroup[]; readonly availability: ReadonlyMap<string, Availability>;
  readonly onMeasured: (measure: Omit<RibbonMeasure, "view" | "scope">) => void; readonly version: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const element = root.current;
    if (!element) return;
    const width = (selector: string) => Math.ceil(element.querySelector<HTMLElement>(selector)?.getBoundingClientRect().width ?? 0);
    onMeasured({
      groups: groups.map((group) => ({
        key: group.group,
        caption: width(`[data-measure-caption="${group.group}"]`) + 16 + 20,
        items: group.actions.map((action) => ({
          ref: action.ref, kind: actionKindOf(action), prominent: action.prominent === true,
          big: width(`[data-measure="${CSS.escape(action.ref)}"][data-size="big"]`),
          small: width(`[data-measure="${CSS.escape(action.ref)}"][data-size="small"]`),
          icon: width(`[data-measure="${CSS.escape(action.ref)}"][data-size="icon"]`),
        })),
      })),
      collapsedGroup: Math.max(...groups.map((group) => width(`[data-measure-collapsed="${group.group}"]`)), 0) + GROUP_CHROME,
      groupChrome: GROUP_CHROME, gap: GAP,
    });
  }, [version]); // eslint-disable-line react-hooks/exhaustive-deps
  const noop = () => undefined;
  return <div ref={root} className="oc-ribbon__measure" aria-hidden inert>
    {groups.map((group) => <div key={group.group}>
      <span className="oc-ribbon__caption" data-measure-caption={group.group}>{group.label}</span>
      <span data-measure-collapsed={group.group} className="oc-ribbon__group-button"><span className="oc-ribbon__stack"><ActionIcon name="dot" size={15} /></span><span>{group.label}<ActionIcon name="chevron-down" size={10} /></span></span>
      {group.actions.map((action) => {
        const available = availability.get(action.ref) ?? { state: "enabled" as const };
        return (["big", "small", "icon"] as const).map((size) => <span key={size} className="oc-ribbon__measure-cell" data-measure={action.ref} data-size={size}>
          <ActionButton action={action} availability={available} size={size === "big" ? "big" : "small"} iconOnly={size === "icon"}
            pressed={null} onRun={noop} measuring /></span>);
      })}
    </div>)}
  </div>;
}

// ---- keyboard ---------------------------------------------------------------------------------

/** Arrow keys move to the nearest control in that direction; Home and End to the ends. */
function moveFocus(event: KeyboardEvent<HTMLDivElement>): void {
  const current = (event.target as HTMLElement).closest<HTMLElement>("[data-ribbon-nav]");
  if (!current || !event.currentTarget.contains(current)) return;
  const items = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-ribbon-nav]")]
    .filter((item) => !item.closest(".oc-ribbon__measure") && item.getClientRects().length > 0);
  if (!items.length) return;
  let next: HTMLElement | undefined;
  if (event.key === "Home") next = items[0];
  else if (event.key === "End") next = items.at(-1);
  else {
    const from = current.getBoundingClientRect();
    const cx = from.left + from.width / 2, cy = from.top + from.height / 2;
    let best = Number.POSITIVE_INFINITY;
    for (const item of items) {
      if (item === current) continue;
      const to = item.getBoundingClientRect();
      const x = to.left + to.width / 2, y = to.top + to.height / 2;
      const ahead = event.key === "ArrowRight" ? to.left >= from.right - 2 : event.key === "ArrowLeft" ? to.right <= from.left + 2
        : event.key === "ArrowDown" ? to.top >= from.bottom - 2 : event.key === "ArrowUp" ? to.bottom <= from.top + 2 : false;
      if (!ahead) continue;
      const horizontal = event.key === "ArrowRight" || event.key === "ArrowLeft";
      // Stay in the row (or column) first; distance across it weighs more.
      const score = horizontal ? Math.abs(x - cx) + Math.abs(y - cy) * 4 : Math.abs(y - cy) + Math.abs(x - cx) * 4;
      if (score < best) { best = score; next = item; }
    }
  }
  if (!next) return;
  event.preventDefault();
  for (const item of items) item.tabIndex = -1;
  next.tabIndex = 0;
  next.focus();
}

// ---- the ribbon --------------------------------------------------------------------------------

export function Ribbon({ groups, availability, target, scope, view, reviewCount, pressed, onRun, onFocusRail }: {
  readonly groups: readonly RibbonGroup[];
  readonly availability: ReadonlyMap<string, Availability>;
  readonly target?: ActionTarget | undefined;
  readonly scope: RibbonScope;
  /** Filters of the current view: the view area, folded into one 筛选 button when narrow. */
  readonly view?: ReactNode;
  readonly reviewCount: number | null;
  readonly pressed: RibbonPress | null;
  readonly onRun: (action: OcAction, variant?: string) => void;
  readonly onFocusRail: (section: "review" | "activity") => void;
}) {
  const actions = useMemo(() => groups.flatMap((group) => group.actions), [groups]);
  const signature = actions.map((action) => `${action.ref}:${availability.get(action.ref)?.state ?? ""}:${action.title}`).join(",");
  const latest = useRef(onRun);
  latest.current = onRun;
  // The palette finds every action of the current selection (each way of a variant action); Enter does what a click does.
  useEffect(() => registerCommands("resource-actions", actions.flatMap((action) => {
    if (availability.get(action.ref)?.state === "disabled") return [];
    const ways = actionVariants(action);
    const base = { group: "surface" as const, detail: actionCommandDetail(action) };
    if (!ways.length) return [{ ...base, id: actionCommandId(action), label: action.title, run: () => latest.current(action) }];
    return ways.map((way, index) => ({ ...base, id: `${actionCommandId(action)}.${way.name}`.slice(0, 128),
      label: index === 0 ? action.title : `${action.title} · ${way.title}`, run: () => latest.current(action, way.name) }));
  })), [signature, target?.kind, target?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const bar = useRef<HTMLDivElement>(null);
  const viewRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [fonts, setFonts] = useState(0);
  const [measured, setMeasured] = useState<Omit<RibbonMeasure, "view" | "scope"> | null>(null);
  const [viewWidths, setViewWidths] = useState<{ full: number; collapsed: number }>({ full: 0, collapsed: 0 });
  const [filtersOpen, setFiltersOpen] = useState(false);
  useEffect(() => {
    const element = bar.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry?.contentRect.width ?? 0)));
    observer.observe(element);
    const loaded = () => setFonts((value) => value + 1);
    void document.fonts?.ready.then(loaded);
    document.fonts?.addEventListener?.("loadingdone", loaded);
    return () => { observer.disconnect(); document.fonts?.removeEventListener?.("loadingdone", loaded); };
  }, []);
  const onMeasured = useCallback((value: Omit<RibbonMeasure, "view" | "scope">) => setMeasured(value), []);

  const plan = useMemo<RibbonPlan | null>(() => {
    if (!measured || !width || !viewWidths.full) return null;
    return planRibbon({ ...measured, scope: { full: SCOPE_FULL, slim: SCOPE_SLIM },
      view: { full: viewWidths.full, collapsed: view ? viewWidths.collapsed || Math.min(viewWidths.full, 160) : viewWidths.full } }, width - 1);
  }, [measured, width, viewWidths, view]);
  const collapsedView = Boolean(view) && plan?.viewCollapsed === true;
  // The view area is measured live: its filters are the page's own controls. Runs after every
  // render on purpose and only sets state when the width really changed, so it settles at once.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useLayoutEffect(() => {
    const element = viewRef.current;
    if (!element) return;
    const current = Math.ceil(element.getBoundingClientRect().width);
    setViewWidths((before) => collapsedView
      ? before.collapsed === current ? before : { ...before, collapsed: current }
      : before.full === current ? before : { ...before, full: current });
  });

  // One stop in the Tab order: the last control used, else the first.
  useLayoutEffect(() => {
    const element = bar.current;
    if (!element) return;
    const items = [...element.querySelectorAll<HTMLElement>("[data-ribbon-nav]")].filter((item) => !item.closest(".oc-ribbon__measure"));
    if (!items.some((item) => item.tabIndex === 0)) { const first = items[0]; if (first) first.tabIndex = 0; }
  });

  const pressedState = pressed;
  const shared = { availability, target, pressed: pressedState, onRun };
  return <div ref={bar} className="oc-ribbon" role="toolbar" aria-label="功能区" data-slim={plan?.slim || undefined}
    onKeyDown={(event) => { if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) moveFocus(event); }}
    onFocus={(event) => {
      const item = (event.target as HTMLElement).closest<HTMLElement>("[data-ribbon-nav]");
      if (!item) return;
      for (const other of event.currentTarget.querySelectorAll<HTMLElement>("[data-ribbon-nav]")) other.tabIndex = other === item ? 0 : -1;
    }}>
    <div className="oc-ribbon__scope" title={`这些操作作用于：${scope.name}`}>
      <small>{scope.kicker}</small>
      <strong>{scope.name}</strong>
      {scope.meta ? <em>{scope.meta}</em> : null}
    </div>
    {groups.map((group) => <RibbonGroupView key={group.group} group={group} plan={plan?.groups.find((item) => item.key === group.group)}
      directIcons={plan?.directIcons ?? false} agentIcons={plan?.agentIcons ?? false} {...shared} />)}
    <div ref={viewRef} className="oc-ribbon__view" data-collapsed={collapsedView || undefined}>
      {view ? collapsedView
        ? <Popover open={filtersOpen} onOpenChange={setFiltersOpen} label="筛选" className="oc-ribbon-filters"
          anchor={<button type="button" className="oc-ribbon__view-button" data-ribbon-nav="" tabIndex={-1} aria-expanded={filtersOpen}
            onClick={() => setFiltersOpen(!filtersOpen)}><ActionIcon name="funnel" size={14} />筛选</button>}>
          <div className="oc-ribbon-filters__body">{view}</div></Popover>
        : <div className="oc-ribbon__filters">{view}</div> : <span className="oc-ribbon__view-spacer" aria-hidden />}
      <button type="button" className="oc-ribbon__rail" data-ribbon-nav="" tabIndex={-1} onClick={() => onFocusRail("review")}>
        <ActionIcon name="inbox" size={14} /><span>等你决定</span>
        {reviewCount === null ? null : <span className="oc-ribbon__count" data-zero={reviewCount === 0 || undefined}>{reviewCount}<span className="oc-visually-hidden"> 项</span></span>}
      </button>
      <button type="button" className="oc-ribbon__rail" data-ribbon-nav="" tabIndex={-1} onClick={() => onFocusRail("activity")}>
        <ActionIcon name="history" size={14} /><span>改动记录</span>
      </button>
    </div>
    <MeasureLayer groups={groups} availability={availability} onMeasured={onMeasured} version={`${signature}|${fonts}`} />
  </div>;
}

// ---- after a click --------------------------------------------------------------------------------

/** What a copy says: the action (and way), the sentence, and whether the clipboard took it. */
export interface CopyNotice {
  readonly ref: string;
  readonly label: string;
  readonly sentence: string;
  readonly failed: boolean;
}

/** A successful copy floats a short dark note over the page; it never pushes the content down. */
export function CopyToast({ notice, onClose }: { readonly notice: CopyNotice; readonly onClose: () => void }) {
  return <div className="oc-ribbon-toast" role="status">
    <i aria-hidden><ActionIcon name="check" size={13} /></i>
    <span>已复制「{notice.label}」</span><small>粘贴到你的 Agent 里发送</small>
    <button type="button" className="quiet" aria-label="关闭提示" onClick={onClose}>✕</button>
  </div>;
}

/** A failed copy stays, with the sentence ready to select by hand. */
export function CopyFailure({ notice, onRetry, onClose }: {
  readonly notice: CopyNotice; readonly onRetry: () => void; readonly onClose: () => void;
}) {
  return <div className="oc-ribbon-strip" role="alert">
    <strong>没能自动复制</strong>
    <code>{notice.sentence}</code>
    <span>请手动选中这句话复制，再粘贴到你的任意 Agent 里发送。</span>
    <button type="button" className="quiet" onClick={onRetry}>再试一次</button>
    <button type="button" className="quiet" aria-label="关闭提示" onClick={onClose}>✕</button>
  </div>;
}

/** A direct action's result: a short note on success, a strip that stays on failure. */
export function NoticeStrip({ text, failed, onClose }: {
  readonly text: string; readonly failed: boolean; readonly onClose: () => void;
}) {
  return failed
    ? <div className="oc-ribbon-strip" role="alert"><span>{text}</span>
      <button type="button" className="quiet" aria-label="关闭提示" onClick={onClose}>✕</button></div>
    : <div className="oc-ribbon-toast" role="status"><i aria-hidden><ActionIcon name="check" size={13} /></i><span>{text}</span>
      <button type="button" className="quiet" aria-label="关闭提示" onClick={onClose}>✕</button></div>;
}
