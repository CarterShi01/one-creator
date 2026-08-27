import { CircleCheck, HardDrive, PlugZap, TriangleAlert } from "lucide-react";
import type { SystemPage } from "../../../contract/experience";
import { useParam } from "../url";
import { absoluteTime } from "../clock";
import { sourceLabel, sourceStateLabel } from "../source-labels";
import { OnboardingDomain } from "./OnboardingDomain";
import { StorageHealthDomain } from "./StorageHealthDomain";

export function SystemDomain({ snapshot, initial = "connections" }: {
  snapshot: SystemPage;
  initial?: "connections" | "health";
}) {
  const [raw, setRaw] = useParam("system", { defaultValue: initial });
  const view = raw === "health" ? "health" : "connections";
  return (
    <section className="grid gap-3">
      <div className="oc-page-head">
        <div>
          <h1 className="oc-page-title">系统与设置</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>管理连接，并明确查看数据源和存储健康。</p>
        </div>
        <div className="oc-segment" role="tablist" aria-label="系统设置视图">
          <button type="button" role="tab" aria-selected={view === "connections"} aria-pressed={view === "connections"} onClick={() => setRaw("connections")}>
            <PlugZap size={13} aria-hidden />连接
          </button>
          <button type="button" role="tab" aria-selected={view === "health"} aria-pressed={view === "health"} onClick={() => setRaw("health")}>
            <HardDrive size={13} aria-hidden />健康
          </button>
        </div>
      </div>
      {view === "connections" ? <OnboardingDomain /> : (
        <div className="grid gap-5">
          <SourceHealth snapshot={snapshot} />
          <StorageHealthDomain snapshot={snapshot} />
        </div>
      )}
    </section>
  );
}

function SourceHealth({ snapshot }: { snapshot: SystemPage }) {
  const entries = Object.entries(snapshot.sources);
  const unavailable = entries.filter(([, source]) => !source.ok).length;
  return (
    <section className="grid gap-3" aria-labelledby="source-health-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="source-health-title" className="m-0 text-[14px] font-semibold" style={{ color: "var(--ink)" }}>数据源</h2>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
            每一项都是上次独立探测的结果；不可用不会被当成空数据。
          </p>
        </div>
        <span className="oc-tag" style={{ color: unavailable ? "var(--warn)" : "var(--ok)" }}>
          {unavailable ? `${unavailable} 项异常` : "全部可达"}
        </span>
      </div>
      <ul className="m-0 grid list-none gap-2 p-0">
        {entries.map(([name, source]) => (
          <li key={name} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-2 gap-y-1 rounded-lg border px-3 py-2.5"
            style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
            {source.ok
              ? <CircleCheck size={14} aria-hidden style={{ color: "var(--ok)" }} className="mt-0.5" />
              : <TriangleAlert size={14} aria-hidden style={{ color: "var(--warn)" }} className="mt-0.5" />}
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                <span className="font-medium" style={{ color: "var(--ink)" }}>{sourceLabel(name)}</span>
                <span style={{ color: source.ok ? "var(--muted)" : "var(--warn)" }}>{sourceStateLabel(source)}</span>
              </div>
              {source.detail && (
                <p className="m-0 mt-1 break-words text-[11px]" style={{ color: "var(--muted)" }}>{source.detail}</p>
              )}
            </div>
            <time className="mono text-[10px]" style={{ color: "var(--muted)" }} dateTime={source.fetched_at ?? undefined}>
              {source.fetched_at ? absoluteTime(source.fetched_at) : "未记录探测时间"}
            </time>
          </li>
        ))}
      </ul>
    </section>
  );
}
