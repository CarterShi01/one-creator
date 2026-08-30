import { Activity, PanelsTopLeft } from "lucide-react";
import { useParam } from "../url";
import { RuntimeWorkbench } from "./RuntimeWorkbench";
import { RuntimeCenter } from "./runtime/RuntimeCenter";

type WorkbenchTab = "center" | "execution";

/** One work domain with two faces: control/observation and live execution. */
export function WorkbenchDomain() {
  const [raw, setRaw] = useParam("workbench", { defaultValue: "center" });
  const tab: WorkbenchTab = raw === "execution" ? "execution" : "center";

  return (
    <section className="grid min-h-full gap-3">
      <div className="oc-page-head px-3 pt-3">
        <div>
          <h1 className="oc-page-title">工作台</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
            在运行中心管理执行资源，在执行台进入具体 Session、终端与文件现场。
          </p>
        </div>
        <div className="oc-segment" role="tablist" aria-label="工作台视图">
          <button type="button" role="tab" aria-selected={tab === "center"}
            aria-pressed={tab === "center"} onClick={() => setRaw("center")}>
            <Activity size={13} aria-hidden />运行中心
          </button>
          <button type="button" role="tab" aria-selected={tab === "execution"}
            aria-pressed={tab === "execution"} onClick={() => setRaw("execution")}>
            <PanelsTopLeft size={13} aria-hidden />执行台
          </button>
        </div>
      </div>
      {tab === "center" ? <RuntimeCenter /> : <RuntimeWorkbench />}
    </section>
  );
}
