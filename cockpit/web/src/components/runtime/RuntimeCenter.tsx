import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import type { RuntimeCenterPage } from "../../../../contract/runtime-center";
import { fetchRuntimeCenter, mutateRuntimeLane, setProjectAutomation } from "../../api";
import { EmptyState } from "../States";
import { navigateToView } from "../../url";

const SUMMARY: Array<[keyof RuntimeCenterPage["summary"], string]> = [
  ["automation_worker", "Automation Worker"], ["prefect", "Prefect"],
  ["automation_projects", "自动化 Project"], ["available_lanes", "可用 Lane"],
  ["online_hosts", "在线 Host"], ["running_sessions", "运行中"],
  ["waiting_human", "等待人工"], ["failed", "失败"],
];

export function RuntimeCenter() {
  const [page, setPage] = useState<RuntimeCenterPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [newLane, setNewLane] = useState({ lane_ref: "", name: "", agent_ref: "",
    placement_selector: "", allowed_projects: "" });
  const [newPolicy, setNewPolicy] = useState({ project: "", lane_ref: "" });
  const refresh = useCallback(async () => {
    setError(null);
    try { setPage(await fetchRuntimeCenter()); }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  const setLaneStatus = async (laneRef: string, revision: number,
                               status: "enabled" | "draining" | "disabled") => {
    setBusy(true); setError(null);
    try {
      await mutateRuntimeLane({ action: "update", lane_ref: laneRef,
        expected_revision: revision, status });
      await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { setBusy(false); }
  };
  const apply = async (operation: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await operation(); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { setBusy(false); }
  };
  if (!page && !error) return <p className="p-4 text-sm">正在读取运行资源…</p>;
  if (!page) return <EmptyState title="运行中心不可达" hint={error ?? "请稍后重试。"} />;
  return <section className="oc-page grid gap-4" aria-labelledby="runtime-center-title">
    <header className="flex flex-wrap items-center gap-2">
      <div className="min-w-0 flex-1">
        <span className="oc-eyebrow">Federated live view</span>
        <h1 id="runtime-center-title" className="oc-page-title">运行中心</h1>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          {page.partial ? "部分来源当前不可用" : "所有来源已观测"} · {page.observed_at}
        </p>
      </div>
      <button type="button" className="oc-btn" onClick={() => void refresh()}>
        <RefreshCw size={13} />刷新
      </button>
      <button type="button" className="oc-btn action-primary" onClick={() => navigateToView("runtime")}>
        打开工作台
      </button>
    </header>
    {error && <p role="alert" className="m-0 text-sm" style={{ color: "var(--crit)" }}>{error}</p>}
    <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
      {SUMMARY.map(([key, label]) => <article className="oc-surface p-3" key={key}>
        <span className="oc-eyebrow">{label}</span>
        <p className="m-0 mt-1 text-xl font-semibold">{String(page.summary[key])}</p>
      </article>)}
    </div>
    <section className="oc-surface p-4">
      <div className="flex flex-wrap gap-2">
        {Object.entries(page.sources).map(([name, source]) => <span className="oc-tag" key={name}
          title={`observed ${source.observed_at}`}>{name} · {source.availability}</span>)}
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        {page.worker.deployments.map((deployment) => <span className="mono" key={deployment.name}>
          {deployment.name}:{deployment.paused ? "paused" : deployment.availability}
        </span>)}
        <span style={{ color: "var(--muted)" }}>最近扫描 {page.worker.last_scan?.started_at ?? "尚未观测"}</span>
      </div>
    </section>
    <section className="oc-surface overflow-x-auto p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="m-0 text-base">Automation Lane</h2>
        <details><summary className="oc-btn cursor-pointer">新建 Lane</summary>
          <form className="mt-2 grid min-w-[18rem] gap-2" onSubmit={(event) => {
            event.preventDefault();
            void apply(() => mutateRuntimeLane({ action: "create",
              lane_ref: newLane.lane_ref.trim(), name: newLane.name.trim(),
              agent_ref: newLane.agent_ref.trim(), placement_selector: newLane.placement_selector.trim(),
              max_concurrency: 1,
              allowed_projects: newLane.allowed_projects.split(/[\s,]+/).filter(Boolean),
              status: "disabled",
            }));
          }}>
            {(["lane_ref", "name", "agent_ref", "placement_selector", "allowed_projects"] as const).map((key) =>
              <label className="grid gap-1 text-xs" key={key}>{key}
                <input required value={newLane[key]}
                  onChange={(event) => setNewLane({ ...newLane, [key]: event.target.value })} />
              </label>)}
            <button className="oc-btn action-primary" disabled={busy}>创建为 disabled</button>
          </form>
        </details>
      </div>
      <table className="mt-3 w-full min-w-[48rem] text-left text-sm"><thead><tr>
        <th>Lane</th><th>Agent</th><th>Placement / Host</th><th>状态</th><th>并发</th><th>活跃</th><th>操作</th>
      </tr></thead><tbody>{page.lanes.map((lane) => <tr key={lane.lane_ref}>
        <td><strong>{lane.name}</strong><br/><span className="mono text-xs">{lane.lane_ref}</span></td>
        <td className="mono text-xs">{lane.agent_ref}</td>
        <td>{lane.placement_selector}<br/><span className="mono text-xs">{lane.resolved_host_ref ?? "未解析"}</span></td>
        <td><span className="oc-tag">{lane.status} · {lane.availability}</span></td>
        <td>{lane.max_concurrency}</td><td>{lane.active_count}</td><td>
          <div className="flex gap-1">
            {lane.status !== "enabled" && <button className="oc-btn" disabled={busy}
              onClick={() => void setLaneStatus(lane.lane_ref, lane.revision, "enabled")}>启用</button>}
            {lane.status === "enabled" && <button className="oc-btn" disabled={busy}
              onClick={() => void setLaneStatus(lane.lane_ref, lane.revision, "draining")}>排空</button>}
            {lane.status !== "disabled" && <button className="oc-btn" disabled={busy}
              onClick={() => void setLaneStatus(lane.lane_ref, lane.revision, "disabled")}>禁用</button>}
          </div>
        </td>
      </tr>)}</tbody></table>
      {!page.lanes.length && <p className="text-sm" style={{ color: "var(--muted)" }}>尚未配置 Lane。</p>}
    </section>
    <section className="oc-surface overflow-x-auto p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="m-0 text-base">Project 自动化范围</h2>
        <form className="flex flex-wrap gap-2" onSubmit={(event) => {
          event.preventDefault();
          void apply(() => setProjectAutomation(newPolicy.project.trim(), {
            enabled: true, default_lane_ref: newPolicy.lane_ref.trim(),
            allowed_lane_refs: [newPolicy.lane_ref.trim()], max_concurrency: 1,
          }));
        }}>
          <input required placeholder="Project slug" value={newPolicy.project}
            onChange={(event) => setNewPolicy({ ...newPolicy, project: event.target.value })} />
          <input required placeholder="默认 Lane" value={newPolicy.lane_ref}
            onChange={(event) => setNewPolicy({ ...newPolicy, lane_ref: event.target.value })} />
          <button className="oc-btn action-primary" disabled={busy}>启用 Project</button>
        </form>
      </div>
      <table className="mt-3 w-full min-w-[40rem] text-left text-sm"><thead><tr>
        <th>Project</th><th>自动化</th><th>默认 Lane</th><th>允许 Lane</th><th>并发</th><th>操作</th>
      </tr></thead><tbody>{page.projects.map((policy) => <tr key={policy.project}>
        <td>{policy.project}</td><td>{policy.enabled ? "enabled" : "disabled"}</td>
        <td>{policy.default_lane_ref ?? "—"}</td><td>{policy.allowed_lane_refs.join(", ") || "—"}</td>
        <td>{policy.max_concurrency}</td><td>{policy.revision === 0 ? <span className="oc-tag">未配置</span> : <button type="button" className="oc-btn" disabled={busy}
          onClick={() => void apply(() => setProjectAutomation(policy.project, {
            enabled: !policy.enabled, default_lane_ref: policy.default_lane_ref,
            allowed_lane_refs: policy.allowed_lane_refs, max_concurrency: policy.max_concurrency,
            ...(policy.revision > 0 ? { expected_revision: policy.revision } : {}),
          }))}>{policy.enabled ? "禁用" : "启用"}</button>}</td>
      </tr>)}</tbody></table>
    </section>
    <section className="grid gap-4 lg:grid-cols-2">
      <div className="oc-surface overflow-x-auto p-4"><h2 className="m-0 text-base">Agent 资源</h2>
        <table className="mt-3 w-full text-left text-sm"><thead><tr><th>Agent</th><th>Harness</th><th>状态</th></tr></thead>
          <tbody>{page.resources.agents.map((agent) => <tr key={agent.ref}>
            <td>{agent.name ?? agent.ref}<br/><span className="mono text-xs">{agent.ref}</span></td>
            <td>{agent.harness ?? "—"}</td><td>{agent.active ? "active" : agent.routable ? "routable" : "registered"}</td>
          </tr>)}</tbody></table>
      </div>
      <div className="oc-surface overflow-x-auto p-4"><h2 className="m-0 text-base">Host 资源</h2>
        <table className="mt-3 w-full text-left text-sm"><thead><tr><th>Host</th><th>在线</th><th>活跃</th><th>等待人工</th></tr></thead>
          <tbody>{page.resources.hosts.map((host) => <tr key={host.ref}>
            <td>{host.name ?? host.ref}<br/><span className="mono text-xs">{host.ref}</span></td>
            <td>{host.online === true ? "online" : host.online === false ? "offline" : "unknown"}</td>
            <td>{host.active_sessions}</td><td>{host.waiting_human}</td>
          </tr>)}</tbody></table>
      </div>
    </section>
    <section className="oc-surface overflow-x-auto p-4">
      <h2 className="m-0 text-base">活跃现场</h2>
      <table className="mt-3 w-full min-w-[48rem] text-left text-sm"><thead><tr>
        <th>现场</th><th>来源</th><th>Task</th><th>Agent / Host</th><th>状态</th><th></th>
      </tr></thead><tbody>{page.sessions.map((session) => <tr key={session.ref}>
        <td>{session.title ?? "未命名 Session"}</td>
        <td>{session.binding?.origin ?? "unbound"}</td>
        <td>{session.binding ? `${session.binding.project} #${session.binding.task_id}` : "—"}</td>
        <td>{session.agent_ref ?? "—"} / {session.host_ref ?? "—"}</td>
        <td><span className="oc-tag">{session.category}</span></td>
        <td><button type="button" className="oc-btn" onClick={() => {
          const url = new URL(window.location.href); url.searchParams.set("v", "runtime");
          url.searchParams.set("session", session.ref);
          if (session.binding) {
            url.searchParams.set("project", session.binding.project);
            url.searchParams.set("task", session.binding.task_id);
            url.searchParams.set("origin", session.binding.origin);
            if (session.binding.lane_ref) url.searchParams.set("lane", session.binding.lane_ref);
          }
          window.history.pushState({}, "", url); window.dispatchEvent(new PopStateEvent("popstate"));
        }}>打开现场</button></td>
      </tr>)}</tbody></table>
      {!page.sessions.length && <p className="text-sm" style={{ color: "var(--muted)" }}>当前没有活跃或最近完成的现场。</p>}
    </section>
  </section>;
}
