import { useEffect, useRef, type ComponentType, type ReactNode } from "react";
import type { FloorplanId } from "@cockpit/frontend-core";

export type FloorplanState = "normal" | "loading" | "empty" | "error" | "partial" | "unavailable";
export interface FloorplanRouteContract {
  readonly canonicalHref: string;
  readonly detailParam?: string;
  readonly restorationKey: string;
}
export interface FloorplanFrameProps {
  readonly floorplan: FloorplanId;
  readonly label: string;
  readonly state?: FloorplanState;
  readonly route: FloorplanRouteContract;
  readonly trace?: ReactNode;
  readonly identity?: ReactNode;
  readonly toolbar?: ReactNode;
  readonly primary?: ReactNode;
  readonly secondary?: ReactNode;
  readonly detail?: ReactNode;
  readonly evidence?: ReactNode;
  readonly onRetry?: () => void;
}

export const floorplanDefinitions: Readonly<Record<FloorplanId, { readonly name: string; readonly slots: readonly string[] }>> = {
  "F1-attention-worklist": { name: "Attention worklist", slots: ["identity", "toolbar", "primary", "detail", "evidence"] },
  "F2-object-workspace": { name: "Object workspace", slots: ["identity", "toolbar", "primary", "detail", "evidence"] },
  "F3-list-object": { name: "List–object", slots: ["toolbar", "primary", "secondary", "detail"] },
  "F3-index-reader": { name: "Index–reader", slots: ["toolbar", "primary", "secondary", "detail"] },
  "F4-hierarchy-browser": { name: "Hierarchy browser", slots: ["toolbar", "primary", "detail", "evidence"] },
  "F5-dense-operations": { name: "Dense operations", slots: ["identity", "toolbar", "primary", "detail", "evidence"] },
  "F6-board-task-object": { name: "Board / task object", slots: ["identity", "toolbar", "primary", "detail", "evidence"] },
  "F7-graph-object-detail": { name: "Graph / object detail", slots: ["toolbar", "primary", "secondary", "detail"] },
  "F8-conversation": { name: "Conversation", slots: ["toolbar", "primary", "secondary", "detail"] },
  "F9-embedded-workbench": { name: "Embedded workbench", slots: ["identity", "primary", "evidence"] },
  "F10-settings-admission": { name: "Settings / admission", slots: ["identity", "primary", "detail", "evidence"] },
};

export function useFocusRestoration(restorationKey: string) {
  const rootRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const root = rootRef.current;
    const target = root?.querySelector<HTMLElement>(`[data-restoration-key="${CSS.escape(restorationKey)}"]`);
    target?.focus({ preventScroll: true });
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
      {onRetry && state === "error" ? <button type="button" onClick={onRetry}>重新载入</button> : null}
    </div>
  );
}

export function FloorplanFrame({
  floorplan, label, state = "normal", route, trace, identity, toolbar, primary, secondary, detail, evidence, onRetry,
}: FloorplanFrameProps) {
  const rootRef = useFocusRestoration(route.restorationKey);
  const definition = floorplanDefinitions[floorplan];
  const interrupted = state !== "normal" && state !== "partial";
  return (
    <section
      ref={rootRef}
      className="oc-floorplan"
      data-floorplan={floorplan}
      data-state={state}
      aria-label={label}
      data-canonical-route={route.canonicalHref}
    >
      {trace ? <div className="oc-floorplan__trace">{trace}</div> : null}
      {identity ? <div className="oc-floorplan__identity">{identity}</div> : null}
      {state === "partial" ? <div className="oc-floorplan__exception" role="status">部分来源暂时不可用；可用数据仍可继续操作。</div> : null}
      {toolbar ? <div className="oc-floorplan__toolbar" role="toolbar" aria-label={`${definition.name} 工具栏`}>{toolbar}</div> : null}
      {interrupted ? <StatePanel state={state} {...(onRetry ? { onRetry } : {})} /> : (
        <div className="oc-floorplan__canvas">
          {primary ? <div className="oc-floorplan__primary" aria-label="主要工作面">{primary}</div> : null}
          {secondary ? <aside className="oc-floorplan__secondary" aria-label="索引或辅助工作面">{secondary}</aside> : null}
          {detail ? <aside className="oc-floorplan__detail" aria-label="详情">{detail}</aside> : null}
        </div>
      )}
      {evidence ? <div className="oc-floorplan__evidence">{evidence}</div> : null}
    </section>
  );
}

type BoundFloorplan = ComponentType<Omit<FloorplanFrameProps, "floorplan">>;
function bindFloorplan(floorplan: FloorplanId): BoundFloorplan {
  return function BoundFloorplan(props) { return <FloorplanFrame {...props} floorplan={floorplan} />; };
}

export const F1AttentionWorklist = bindFloorplan("F1-attention-worklist");
export const F2ObjectWorkspace = bindFloorplan("F2-object-workspace");
export const F3ListObject = bindFloorplan("F3-list-object");
export const F3IndexReader = bindFloorplan("F3-index-reader");
export const F4HierarchyBrowser = bindFloorplan("F4-hierarchy-browser");
export const F5DenseOperations = bindFloorplan("F5-dense-operations");
export const F6BoardTaskObject = bindFloorplan("F6-board-task-object");
export const F7GraphObjectDetail = bindFloorplan("F7-graph-object-detail");
export const F8Conversation = bindFloorplan("F8-conversation");
export const F9EmbeddedWorkbench = bindFloorplan("F9-embedded-workbench");
export const F10SettingsAdmission = bindFloorplan("F10-settings-admission");

export function F0ContextShell({
  label, globalNav, contextNav, trace, workspace, transientLayer,
}: {
  readonly label: string;
  readonly globalNav: ReactNode;
  readonly contextNav?: ReactNode;
  readonly trace: ReactNode;
  readonly workspace: ReactNode;
  readonly transientLayer?: ReactNode;
}) {
  return (
    <div className="oc-context-shell" aria-label={label}>
      <nav className="oc-context-shell__global" aria-label="全局导航">{globalNav}</nav>
      {contextNav ? <aside className="oc-context-shell__context" aria-label="上下文导航">{contextNav}</aside> : null}
      <div className="oc-context-shell__trace">{trace}</div>
      <main className="oc-context-shell__workspace">{workspace}</main>
      {transientLayer ? <div className="oc-context-shell__transient">{transientLayer}</div> : null}
    </div>
  );
}
