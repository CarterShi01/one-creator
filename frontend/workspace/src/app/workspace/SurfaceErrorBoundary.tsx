import { Component, type ErrorInfo, type ReactNode } from "react";
import { recordDiagnostic } from "@/platform/diagnostics";
import { getPlatformBridge } from "@/platform/runtime";

interface BoundaryProps { readonly children: ReactNode; readonly resetKey?: string; }
interface BoundaryState { readonly failed: boolean; readonly resetKey: string; }

export class SurfaceErrorBoundary extends Component<BoundaryProps, BoundaryState> {
  override state = { failed: false, resetKey: this.props.resetKey ?? "" };
  static getDerivedStateFromProps(props: BoundaryProps, state: BoundaryState) {
    const resetKey = props.resetKey ?? "";
    return resetKey !== state.resetKey ? { failed: false, resetKey } : null;
  }
  static getDerivedStateFromError() { return { failed: true }; }
  override componentDidCatch(error: Error, _info: ErrorInfo) {
    recordDiagnostic("error", { event: "surface-error", error: error.name });
  }
  override render() {
    if (this.state.failed) return <section className="oc-next-recovery" role="alert">
      <h1>这个页面暂时无法显示</h1><p>你可以重试。{getPlatformBridge().capabilities.diagnostics ? "也可以在设置中导出诊断日志。" : "其他页面仍可使用。"}</p>
      <button type="button" onClick={() => this.setState({ failed: false })}>重新打开</button>
    </section>;
    return this.props.children;
  }
}
