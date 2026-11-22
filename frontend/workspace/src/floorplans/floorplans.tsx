import { useEffect, useRef, useState, type ComponentType, type MouseEvent, type ReactNode } from "react";
import type { FloorplanId } from "@frontend/frontend-core";
import { Dialog, SplitPane } from "../ui/primitives";
import { useWorkspaceUiApi } from "../state/workspace-ui/WorkspaceUiProvider";

export type FloorplanState = "normal" | "loading" | "empty" | "error" | "partial" | "unavailable";
export interface FloorplanNavigationTarget {
  readonly href: string;
  readonly label: string;
  readonly restorationKey?: string;
}
export interface FloorplanRouteContract {
  readonly canonicalHref: string;
  readonly detailParam?: string;
  readonly detailPresentation?: "drawer" | "split";
  readonly detailPersistent?: boolean;
  readonly selectionActive?: boolean;
  /** Mobile drill-in state for a secondary directory, independent from detail drawers. */
  readonly secondarySelectionActive?: boolean;
  readonly restorationKey: string;
  readonly parent?: FloorplanNavigationTarget;
  readonly returnTo?: FloorplanNavigationTarget;
}

function WorkspaceEnvelope({
  interrupted, state, secondary, primary, detail, detailOpen, detailPresentation, onDismissDetail, onRetry,
}: {
  readonly interrupted: boolean;
  readonly state: FloorplanState;
  readonly secondary?: ReactNode;
  readonly primary?: ReactNode;
  readonly detail?: ReactNode;
  readonly detailOpen: boolean;
  readonly detailPresentation: "drawer" | "split";
  readonly onDismissDetail?: () => void;
  readonly onRetry?: () => void;
}) {
  const [root, setRoot] = useState<HTMLDivElement | null>(null);
  const ui = useWorkspaceUiApi();
  const [resizable, setResizable] = useState(false);
  useEffect(() => {
    const element = root;
    if (!element) return;
    const pointer = window.matchMedia("(hover: hover) and (pointer: fine)");
    const update = () => setResizable(pointer.matches && element.clientWidth >= 900);
    const observer = new ResizeObserver(update);
    observer.observe(element); pointer.addEventListener("change", update); update();
    return () => { observer.disconnect(); pointer.removeEventListener("change", update); };
  }, [root]);
  const statePanel = interrupted
    ? <StatePanel state={state as Exclude<FloorplanState, "normal" | "partial">} {...(onRetry ? { onRetry } : {})} />
    : null;
  const main = <div className="oc-floorplan__main">
        {!interrupted && secondary ? <aside className="oc-floorplan__secondary" aria-label="索引或辅助工作面">{secondary}</aside> : null}
        <div className="oc-floorplan__primary" aria-label="主要工作面">{statePanel ?? primary}</div>
      </div>;
  const contents = <>
        {onDismissDetail ? <div className="oc-floorplan__detail-controls"><button type="button" onClick={onDismissDetail} aria-label="关闭详情" title="关闭详情">
          <svg aria-hidden="true" viewBox="0 0 20 20" width="18" height="18"><path d="m5 5 10 10M15 5 5 15" /></svg>
        </button></div> : null}
        {detail}
      </>;
  const details = <aside className="oc-floorplan__detail" aria-label="详情" data-presentation={detailPresentation}>{contents}</aside>;
  const visible = !interrupted && Boolean(detail) && detailOpen;
  return (
    <div ref={setRoot} className="oc-floorplan__canvas">
      {visible && detailPresentation === "split" && resizable
        ? <SplitPane label="详情分栏" size={ui?.getState().detailPaneSize ?? 420} onSize={(size) => ui?.getState().setDetailPaneSize(size)}
          primary={main} secondary={details} />
        : <>{main}{visible ? detailPresentation === "drawer" && onDismissDetail
          ? root && <Dialog open modal={false} role="complementary" container={root} title="详情" className="oc-floorplan-detail-dialog"
            onOpenAutoFocus={(event) => event.preventDefault()} onInteractOutside={(event) => event.preventDefault()}
            onOpenChange={(open) => { if (!open) onDismissDetail(); }}>{contents}</Dialog>
          : details : null}</>}
    </div>
  );
}
export interface FloorplanFrameProps {
  readonly floorplan: FloorplanId;
  readonly label: string;
  readonly state?: FloorplanState;
  readonly route: FloorplanRouteContract;
  readonly trace?: ReactNode;
  readonly identity?: ReactNode;
  readonly tertiaryNavigation?: ReactNode;
  readonly toolbar?: ReactNode;
  readonly primary?: ReactNode;
  readonly secondary?: ReactNode;
  readonly detail?: ReactNode;
  readonly evidence?: ReactNode;
  readonly onRetry?: () => void;
  readonly onNavigate?: (href: string) => void;
}

export const floorplanDefinitions: Readonly<Record<FloorplanId, { readonly name: string; readonly slots: readonly string[] }>> = {
  "F1-attention-worklist": { name: "Attention worklist", slots: ["identity", "toolbar", "primary", "detail", "evidence"] },
  "F2-object-workspace": { name: "Object workspace", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F3-list-object": { name: "List–object", slots: ["identity", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F3-index-reader": { name: "Index–reader", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F4-hierarchy-browser": { name: "Hierarchy browser", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F5-dense-operations": { name: "Dense operations", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "detail", "evidence"] },
  "F6-board-task-object": { name: "Board / task object", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F7-graph-object-detail": { name: "Graph / object detail", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F8-conversation": { name: "Conversation", slots: ["identity", "tertiaryNavigation", "toolbar", "primary", "secondary", "detail", "evidence"] },
  "F10-settings-admission": { name: "Settings / admission", slots: ["identity", "tertiaryNavigation", "primary", "detail", "evidence"] },
  // Not a floorplan component: the round-one resource template (surfaces/resource/ResourcePage).
  "R-resource-page": { name: "Resource page", slots: ["ribbon", "collection", "object", "rail"] },
};

const returnFocusStorageKey = "oc.floorplan.return-focus";

export function useFocusRestoration(restorationKey: string) {
  const rootRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const restore = (event?: Event) => {
      let pending: string | null = null;
      try { pending = window.sessionStorage.getItem(returnFocusStorageKey); } catch { /* Storage may be unavailable in hardened contexts. */ }
      const requested = event instanceof CustomEvent && typeof event.detail?.key === "string"
        ? event.detail.key
        : pending ?? restorationKey;
      const active = document.activeElement;
      if (!event && !pending && active instanceof HTMLElement && active !== document.body
        && !rootRef.current?.contains(active)) return;
      const escaped = CSS.escape(requested);
      const target = rootRef.current?.querySelector<HTMLElement>(`[data-restoration-key="${escaped}"], #${escaped}`);
      target?.focus({ preventScroll: true });
      if (target && pending === requested) {
        try { window.sessionStorage.removeItem(returnFocusStorageKey); } catch { /* Storage may be unavailable in hardened contexts. */ }
      }
    };
    restore();
    window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [restorationKey]);
  return rootRef;
}

function StatePanel({ state, onRetry }: { readonly state: Exclude<FloorplanState, "normal" | "partial">; readonly onRetry?: () => void }) {
  const copy = {
    loading: ["正在读取工作面", "当前位置会保留，数据到达后继续。"],
    empty: ["当前范围没有内容", "调整筛选，或创建第一条可处理事项。"],
    error: ["工作面没有载入", "检查连接后重试；当前链接可以安全刷新。"],
    unavailable: ["此工作面在当前平台不可用", "保留上下文，并转到受支持的平台继续。"],
  }[state];
  return (
    <div className="oc-floorplan-state" role={state === "error" ? "alert" : "status"} data-state={state}>
      <span aria-hidden>{state === "loading" ? "◌" : state === "empty" ? "○" : "!"}</span>
      <strong>{copy[0]}</strong>
      <p>{copy[1]}</p>
      {onRetry ? <button type="button" onClick={onRetry}>{state === "error" ? "重新载入" : "重新检查"}</button> : null}
    </div>
  );
}

export function FloorplanFrame({
  floorplan, label, state = "normal", route, trace, identity, tertiaryNavigation, toolbar, primary, secondary, detail, evidence, onRetry, onNavigate,
}: FloorplanFrameProps) {
  const rootRef = useFocusRestoration(route.restorationKey);
  const definition = floorplanDefinitions[floorplan];
  const interrupted = state !== "normal" && state !== "partial";
  const exit = route.returnTo ?? route.parent;
  const detailOpen = Boolean(detail && !interrupted && (!route.detailParam || route.detailPersistent || route.selectionActive));
  const detailPresentation = route.detailPresentation ?? (route.detailParam ? "drawer" : "split");
  const dismissDetail = route.detailParam && route.selectionActive && !route.detailPersistent ? () => {
    const target = new URL(window.location.href);
    target.searchParams.delete(route.detailParam!);
    window.history.replaceState(window.history.state, "", `${target.pathname}${target.search}${target.hash}`);
    window.dispatchEvent(new Event("cockpit-route-change"));
    window.setTimeout(() => window.dispatchEvent(new CustomEvent("cockpit-focus-restoration", {
      detail: { key: route.restorationKey },
    })));
  } : undefined;
  const followExit = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!onNavigate || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (exit?.restorationKey) {
      try { window.sessionStorage.setItem(returnFocusStorageKey, exit.restorationKey); } catch { /* The URL remains the source of navigation truth. */ }
    }
    onNavigate(exit!.href);
    if (exit?.restorationKey) {
      window.setTimeout(() => window.dispatchEvent(new CustomEvent("cockpit-focus-restoration", {
        detail: { key: exit.restorationKey },
      })));
    }
  };
  return (
    <section
      ref={rootRef}
      className="oc-floorplan"
      data-floorplan={floorplan}
      data-state={state}
      data-has-secondary={secondary ? true : undefined}
      data-has-detail={detail ? true : undefined}
      data-detail-open={detailOpen ? true : undefined}
      data-detail-presentation={detailOpen ? detailPresentation : undefined}
      data-selection-active={route.selectionActive ? true : undefined}
      data-secondary-selection-active={route.secondarySelectionActive ? true : undefined}
      data-detail-route={route.detailParam ? true : undefined}
      data-has-route-exit={exit ? true : undefined}
      data-route-exit-kind={route.returnTo ? "return" : route.parent ? "parent" : undefined}
      aria-label={label}
      data-canonical-route={route.canonicalHref}
    >
      {trace ? <div className="oc-floorplan__trace">{trace}</div> : null}
      {identity ? <div className="oc-floorplan__identity">
        {exit ? <a className="oc-floorplan__back" href={exit.href} aria-label={exit.label} title={exit.label} onClick={followExit}>
          <svg aria-hidden="true" viewBox="0 0 20 20" width="20" height="20"><path d="M11.75 4.25 6 10l5.75 5.75M6.5 10H17" /></svg>
        </a> : null}
        {identity}
      </div> : null}
      {tertiaryNavigation ? <div className="oc-floorplan__tertiary-navigation">{tertiaryNavigation}</div> : null}
      {state === "partial" ? <div className="oc-floorplan__exception" role="status">部分来源暂时不可用；可用数据仍可继续操作。</div> : null}
      {toolbar ? <div className="oc-floorplan__toolbar" role="toolbar" aria-label={`${definition.name} 工具栏`}>{toolbar}</div> : null}
      <WorkspaceEnvelope
        interrupted={interrupted}
        state={state}
        secondary={secondary}
        primary={primary}
        detail={detail}
        detailOpen={detailOpen}
        detailPresentation={detailPresentation}
        {...(dismissDetail ? { onDismissDetail: dismissDetail } : {})}
        {...(onRetry ? { onRetry } : {})}
      />
      {evidence ? <div className="oc-floorplan__evidence">{evidence}</div> : null}
    </section>
  );
}

type FrameKey = "label" | "state" | "route" | "trace" | "onRetry" | "onNavigate";
type SlotKey = "identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence";
type BoundFloorplan<K extends SlotKey> = ComponentType<Pick<FloorplanFrameProps, FrameKey | K>>;
function bindFloorplan<K extends SlotKey>(floorplan: FloorplanId): BoundFloorplan<K> {
  return function BoundFloorplan(props) { return <FloorplanFrame {...props} floorplan={floorplan} />; };
}

export const F1AttentionWorklist = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "detail" | "evidence">("F1-attention-worklist");
export const F2ObjectWorkspace = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F2-object-workspace");
export const F3ListObject = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F3-list-object");
export const F3IndexReader = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F3-index-reader");
export const F4HierarchyBrowser = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F4-hierarchy-browser");
export const F5DenseOperations = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "detail" | "evidence">("F5-dense-operations");
export const F6BoardTaskObject = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F6-board-task-object");
export const F7GraphObjectDetail = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F7-graph-object-detail");
export const F8Conversation = bindFloorplan<"identity" | "tertiaryNavigation" | "toolbar" | "primary" | "secondary" | "detail" | "evidence">("F8-conversation");
export const F10SettingsAdmission = bindFloorplan<"identity" | "tertiaryNavigation" | "primary" | "detail" | "evidence">("F10-settings-admission");

export function F0ContextShell({
  label, systemBar, navigation, navigationCollapsed = false, workspace, transientLayer,
}: {
  readonly label: string;
  readonly systemBar: ReactNode;
  readonly navigation: ReactNode;
  readonly navigationCollapsed?: boolean;
  readonly workspace: ReactNode;
  readonly transientLayer?: ReactNode;
}) {
  return (
    <div className="oc-context-shell" aria-label={label} data-navigation-collapsed={navigationCollapsed || undefined}>
      <div className="oc-context-shell__system">{systemBar}</div>
      <aside className="oc-context-shell__navigation">{navigation}</aside>
      <main className="oc-context-shell__workspace">{workspace}</main>
      {transientLayer ? <div className="oc-context-shell__transient">{transientLayer}</div> : null}
    </div>
  );
}
