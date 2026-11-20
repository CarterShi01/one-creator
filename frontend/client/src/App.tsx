import { WorkspaceApplication } from "@frontend/workspace";
import { DesktopWorkspaceShell } from "./app/shell/DesktopWorkspaceShell";
import { ConnectionApplication } from "./connection/ConnectionApplication";
import { SurfaceErrorBoundary } from "@/app/workspace/SurfaceErrorBoundary";
import type { NativeHost } from "./native";
import { useClientLocation } from "./router";
import { DesktopSettings } from "@/app/chrome/DesktopSettings";
import { useEffect, useState } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import { Dialog } from "@/ui/primitives";

export function DesktopApplication() {
  return <WorkspaceApplication shell={DesktopWorkspaceShell} />;
}

export function ClientApplication({ host }: { readonly host: NativeHost | null }) {
  const [dropError, setDropError] = useState(false);
  useEffect(() => {
    const bridge = getPlatformBridge();
    if (!bridge.capabilities.fileDrop) return;
    return bridge.observeFileDrop((files) => {
      if (!files.length) { setDropError(true); return; }
      const event = new CustomEvent("cockpit-files-dropped", { cancelable: true, detail: files });
      if (window.dispatchEvent(event)) setDropError(true);
    });
  }, []);
  const href = useClientLocation();
  const connection = host !== null && href.split(/[?#]/, 1)[0] === "/connect";
  return <>
    {/* macOS has no title bar: the screens shown before the shell borrow this strip to move the window by. */}
    {host?.platform === "darwin" ? <div className="oc-mac-drag-strip" aria-hidden="true" /> : null}
    <DesktopSettings />
    <Dialog open={dropError} title="当前工作面不接收文件" onOpenChange={setDropError}>
      <p>请进入项目资料目录，或到系统文件页导入空间压缩包。文件没有上传或执行。</p>
      <button type="button" onClick={() => setDropError(false)}>知道了</button>
    </Dialog>
    <SurfaceErrorBoundary resetKey={connection ? "connection" : "workspace"}>
      {connection && host ? <ConnectionApplication host={host} /> : <DesktopApplication />}
    </SurfaceErrorBoundary>
  </>;
}
