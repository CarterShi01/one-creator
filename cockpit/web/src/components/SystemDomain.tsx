import { CircleCheck, FolderOpen, GitBranch, HardDrive, PlugZap, TriangleAlert } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import type { SystemPage } from "../../../contract/experience";
import { useRoleMapQuery } from "../query/experience";
import { useParam } from "../url";
import { absoluteTime } from "../clock";
import { sourceLabel, sourceStateLabel } from "../source-labels";
import { OnboardingDomain } from "./OnboardingDomain";
import { RoleMapDomain } from "./RoleMapDomain";
import { StorageHealthDomain } from "./StorageHealthDomain";
import { sourceOwnerRoute } from "../source-route";
import { RouteLink } from "./RouteLink";

export function SystemDomain({ page, initial = "connections", files }: {
  page: SystemPage;
  initial?: "connections" | "files" | "health" | "map";
  files?: ReactNode;
}) {
  const [raw, setRaw] = useParam("system", { defaultValue: initial });
  const view = raw === "files" || raw === "health" || raw === "map" ? raw : "connections";
  const roleMap = useRoleMapQuery(view === "map");
  return (
    <section className="grid gap-3">
      <div className="oc-page-head">
        <div>
          <h1 className="oc-page-title">系统与设置</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>管理连接、文件与健康，并从两个 MCP 命令面探索系统架构。</p>
        </div>
        <div className="oc-segment" role="tablist" aria-label="系统设置视图">
          <button type="button" role="tab" aria-selected={view === "connections"} aria-pressed={view === "connections"} onClick={() => setRaw("connections")}>
            <PlugZap size={13} aria-hidden />连接
          </button>
          <button type="button" role="tab" aria-selected={view === "files"} aria-pressed={view === "files"} onClick={() => setRaw("files")}>
            <FolderOpen size={13} aria-hidden />文件
          </button>
          <button type="button" role="tab" aria-selected={view === "health"} aria-pressed={view === "health"} onClick={() => setRaw("health")}>
            <HardDrive size={13} aria-hidden />健康
          </button>
          <button type="button" role="tab" aria-selected={view === "map"} aria-pressed={view === "map"} onClick={() => setRaw("map")}>
            <GitBranch size={13} aria-hidden />系统架构
          </button>
        </div>
      </div>
      {view === "connections" ? <OnboardingDomain /> : view === "files" ? (
        files ?? <p className="oc-muted">文件空间暂不可用。</p>
      ) : view === "map" ? (
        roleMap.isPending ? <RoleMapState message="正在载入 MCP Role 图谱…" />
          : roleMap.isError ? <RoleMapState message={`图谱不可用：${roleMap.error.message}`} error />
            : <RoleMapDomain value={roleMap.data} />
      ) : (
        <div className="grid gap-5">
          <SourceHealth page={page} />
          <StorageHealthDomain page={page} />
        </div>
      )}
    </section>
  );
}

function RoleMapState({ message, error = false }: { message: string; error?: boolean }) {
  return (
    <div className="rounded-xl border p-6 text-sm" style={{
      borderColor: error ? "var(--crit)" : "var(--line)",
      background: "var(--panel)",
      color: error ? "var(--crit)" : "var(--muted)",
    }}>{message}</div>
  );
}

function SourceHealth({ page }: { page: SystemPage }) {
  const [selected, setSelected] = useParam("source", { replace: false });
  const entries = Object.entries(page.sources);
  const selectedExists = !selected || entries.some(([name]) => name === selected);
  const unavailable = entries.filter(([, source]) => !source.ok).length;
  useEffect(() => {
    if (!selected) return;
    window.requestAnimationFrame(() => {
      const target = document.getElementById(`source-${selected}`);
      target?.scrollIntoView({ block: "center" });
      target?.focus({ preventScroll: true });
    });
  }, [selected]);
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
      {!selectedExists && <div className="oc-surface flex flex-wrap items-center justify-between gap-2 p-3" role="status">
        <p className="m-0 text-sm" style={{ color: "var(--warn)" }}>这个数据源不存在或当前身份不可见。</p>
        <button type="button" className="oc-btn" onClick={() => setSelected("")}>清除失效定位</button>
      </div>}
      <ul className="m-0 grid list-none gap-2 p-0">
        {entries.map(([name, source]) => (
          <li id={`source-${name}`} key={name} tabIndex={-1} aria-current={selected === name ? "true" : undefined}
            className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-2 gap-y-1 rounded-lg border px-3 py-2.5"
            style={{ borderColor: selected === name ? "var(--accent-dim)" : "var(--line)", background: selected === name ? "var(--accent-ghost)" : "var(--panel2)" }}>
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
              {sourceOwnerRoute(name) && (
                <RouteLink route={sourceOwnerRoute(name)!} className="mt-1 inline-flex text-[11px]" title={`查看${sourceLabel(name)}所属模块`}>
                  查看所属模块 →
                </RouteLink>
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
