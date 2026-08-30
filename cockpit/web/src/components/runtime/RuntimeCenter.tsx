import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import type { RuntimeCenterPage } from "../../../../contract/runtime-center";
import {
  fetchRuntimeCenter, mutateProjectWorkspace, mutateRuntimeRunner,
  setProjectAutomation,
} from "../../api";
import { EmptyState } from "../States";
import { navigateWithParams } from "../../url";

const SUMMARY: Array<[keyof RuntimeCenterPage["summary"], string]> = [
  ["automation_worker", "Automation Worker"], ["prefect", "Prefect"],
  ["automation_projects", "自动化 Project"], ["confirmed_workspaces", "已确认工作区"],
  ["available_runners", "可用 Runner"], ["online_hosts", "在线 Host"],
  ["running_sessions", "运行中"], ["waiting_human", "等待人工"], ["failed", "失败"],
];

function openSession(session: RuntimeCenterPage["sessions"][number]) {
  const url = new URL(window.location.href);
  url.searchParams.set("v", "workbench");
  url.searchParams.set("workbench", "execution");
  url.searchParams.set("session", session.ref);
  if (session.binding) {
    url.searchParams.set("project", session.binding.project);
    url.searchParams.set("task", session.binding.task_id);
    url.searchParams.set("origin", session.binding.origin);
  }
  window.history.pushState({}, "", url);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function RuntimeCenter() {
  const [page, setPage] = useState<RuntimeCenterPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [newRunner, setNewRunner] = useState({
    runner_ref: "", name: "", machine_ref: "", hand: "", agent_ref: "",
  });
  const [newPolicy, setNewPolicy] = useState("");
  const [workspaceDrafts, setWorkspaceDrafts] = useState<Record<string, {
    machine_ref: string; workspace: string; fingerprint: string;
  }>>({});

  const refresh = useCallback(async () => {
    setError(null);
    try { setPage(await fetchRuntimeCenter()); }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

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
        <span className="oc-eyebrow">Global operations</span>
        <h2 id="runtime-center-title" className="m-0 text-base font-semibold">运行中心</h2>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          全局资源与自动运行；具体 Session 操作进入执行台 · {page.observed_at}
        </p>
      </div>
      <button type="button" className="oc-btn" onClick={() => void refresh()}>
        <RefreshCw size={13} />刷新
      </button>
      <button type="button" className="oc-btn action-primary" onClick={() => navigateWithParams({
        v: "workbench", workbench: "execution",
      })}>
        打开执行台
      </button>
    </header>
    {error && <p role="alert" className="m-0 text-sm" style={{ color: "var(--crit)" }}>{error}</p>}

    <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-5">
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
        <span style={{ color: "var(--muted)" }}>
          最近扫描 {page.worker.last_scan?.started_at ?? "尚未观测"}
        </span>
      </div>
    </section>

    <section className="oc-surface overflow-x-auto p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><h2 className="m-0 text-base">Project 工作区与自动化</h2>
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
            每个 Project 只有一个当前可写位置；移动后必须重新确认。
          </p></div>
        <form className="flex gap-2" onSubmit={(event) => {
          event.preventDefault();
          void apply(() => setProjectAutomation(newPolicy.trim(), { enabled: true, max_concurrency: 1 }));
        }}>
          <input required placeholder="Project slug" value={newPolicy}
            onChange={(event) => setNewPolicy(event.target.value)} />
          <button className="oc-btn action-primary" disabled={busy}>启用 Project</button>
        </form>
      </div>
      <table className="mt-3 w-full min-w-[68rem] text-left text-sm"><thead><tr>
        <th>Project</th><th>Machine</th><th>Workspace</th><th>确认</th><th>自动化</th><th>并发</th><th>操作</th>
      </tr></thead><tbody>{page.projects.map((policy) => {
        const draft = workspaceDrafts[policy.project] ?? {
          machine_ref: policy.workspace?.machine_ref ?? "",
          workspace: policy.workspace?.workspace ?? "",
          fingerprint: "",
        };
        const setDraft = (key: keyof typeof draft, value: string) => setWorkspaceDrafts({
          ...workspaceDrafts, [policy.project]: { ...draft, [key]: value },
        });
        return <tr key={policy.project}>
          <td><strong>{policy.project}</strong></td>
          <td><input aria-label={`${policy.project} machine`} value={draft.machine_ref}
            placeholder="machine://..." onChange={(event) => setDraft("machine_ref", event.target.value)} /></td>
          <td><input aria-label={`${policy.project} workspace`} value={draft.workspace}
            placeholder="/absolute/project/root" onChange={(event) => setDraft("workspace", event.target.value)} /></td>
          <td><span className="oc-tag">{policy.workspace?.verification ?? "未配置"}</span>
            {policy.workspace?.verification === "unverified" && <div className="mt-1 flex gap-1">
              <input aria-label={`${policy.project} fingerprint`} value={draft.fingerprint}
                placeholder="root fingerprint" onChange={(event) => setDraft("fingerprint", event.target.value)} />
              <button type="button" className="oc-btn" disabled={busy || draft.fingerprint.length !== 64}
                onClick={() => void apply(() => mutateProjectWorkspace({ action: "confirm",
                  project: policy.project, expected_revision: policy.workspace?.revision ?? 0,
                  root_fingerprint: draft.fingerprint }))}>确认</button>
            </div>}
          </td>
          <td>{policy.enabled ? "enabled" : "disabled"}</td><td>{policy.max_concurrency}</td>
          <td><div className="flex flex-wrap gap-1">
            <button type="button" className="oc-btn" disabled={busy || !draft.machine_ref || !draft.workspace}
              onClick={() => void apply(() => mutateProjectWorkspace({ action: "set",
                project: policy.project, machine_ref: draft.machine_ref.trim(),
                workspace: draft.workspace.trim(),
                ...(policy.workspace ? { expected_revision: policy.workspace.revision } : {}),
              }))}>{policy.workspace ? "移动/更新" : "设置位置"}</button>
            <button type="button" className="oc-btn" disabled={busy || policy.revision === 0}
              onClick={() => void apply(() => setProjectAutomation(policy.project, {
                enabled: !policy.enabled, max_concurrency: policy.max_concurrency,
                expected_revision: policy.revision,
              }))}>{policy.enabled ? "禁用自动化" : "启用自动化"}</button>
          </div></td>
        </tr>;
      })}</tbody></table>
    </section>

    <section className="oc-surface overflow-x-auto p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><h2 className="m-0 text-base">Automation Runners</h2>
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
            Runner 是中心 Worker 可用的 Machine+Hand 资源，不是独立常驻 consumer。
          </p></div>
        <details><summary className="oc-btn cursor-pointer">新建 Runner</summary>
          <form className="mt-2 grid min-w-[18rem] gap-2" onSubmit={(event) => {
            event.preventDefault();
            void apply(() => mutateRuntimeRunner({ action: "create",
              runner_ref: newRunner.runner_ref.trim(), name: newRunner.name.trim(),
              machine_ref: newRunner.machine_ref.trim(), hand: newRunner.hand.trim(),
              agent_ref: newRunner.agent_ref.trim(), max_concurrency: 1, status: "disabled",
            }));
          }}>
            {(["runner_ref", "name", "machine_ref", "hand", "agent_ref"] as const).map((key) =>
              <label className="grid gap-1 text-xs" key={key}>{key}
                <input required value={newRunner[key]}
                  onChange={(event) => setNewRunner({ ...newRunner, [key]: event.target.value })} />
              </label>)}
            <button className="oc-btn action-primary" disabled={busy}>创建为 disabled</button>
          </form>
        </details>
      </div>
      <table className="mt-3 w-full min-w-[64rem] text-left text-sm"><thead><tr>
        <th>Runner</th><th>Machine</th><th>Hand</th><th>Agent / Harness</th><th>Host</th><th>状态</th><th>活跃</th><th>操作</th>
      </tr></thead><tbody>{page.runners.map((runner) => <tr key={runner.runner_ref}>
        <td><strong>{runner.name}</strong><br/><span className="mono text-xs">{runner.runner_ref}</span></td>
        <td className="mono text-xs">{runner.machine_ref}</td><td>{runner.hand}</td>
        <td className="mono text-xs">{runner.agent_ref}<br/>{runner.resolved_agent_harness ?? "未解析"}</td>
        <td className="mono text-xs">{runner.resolved_host_ref ?? "未链接"}</td>
        <td><span className="oc-tag">{runner.status} · {runner.availability}</span>
          {!!runner.availability_reasons.length && <div className="text-xs" style={{ color: "var(--crit)" }}>
            {runner.availability_reasons.join(", ")}</div>}</td>
        <td>{runner.active_count} / {runner.max_concurrency}</td><td><div className="flex gap-1">
          {runner.status !== "enabled" && <button className="oc-btn" disabled={busy}
            onClick={() => void apply(() => mutateRuntimeRunner({ action: "update",
              runner_ref: runner.runner_ref, expected_revision: runner.revision, status: "enabled" }))}>启用</button>}
          {runner.status === "enabled" && <button className="oc-btn" disabled={busy}
            onClick={() => void apply(() => mutateRuntimeRunner({ action: "update",
              runner_ref: runner.runner_ref, expected_revision: runner.revision, status: "draining" }))}>排空</button>}
          {runner.status !== "disabled" && <button className="oc-btn" disabled={busy}
            onClick={() => void apply(() => mutateRuntimeRunner({ action: "update",
              runner_ref: runner.runner_ref, expected_revision: runner.revision, status: "disabled" }))}>禁用</button>}
        </div></td>
      </tr>)}</tbody></table>
      {!page.runners.length && <p className="text-sm" style={{ color: "var(--muted)" }}>尚未配置 Runner。</p>}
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
      <table className="mt-3 w-full min-w-[56rem] text-left text-sm"><thead><tr>
        <th>现场</th><th>来源</th><th>Task</th><th>Hand / Runner</th><th>Agent / Host</th><th>状态</th><th></th>
      </tr></thead><tbody>{page.sessions.map((session) => <tr key={session.ref}>
        <td>{session.title ?? "未命名 Session"}</td><td>{session.binding?.origin ?? "unbound"}</td>
        <td>{session.binding ? `${session.binding.project} #${session.binding.task_id}` : "—"}</td>
        <td>{session.attempt?.resolved_hand ?? "—"} / {session.attempt?.runner_ref ?? session.binding?.runner_ref ?? "—"}</td>
        <td>{session.agent_ref ?? "—"} / {session.host_ref ?? "—"}</td>
        <td><span className="oc-tag">{session.category}</span></td>
        <td><button type="button" className="oc-btn" onClick={() => openSession(session)}>打开现场</button></td>
      </tr>)}</tbody></table>
      {!page.sessions.length && <p className="text-sm" style={{ color: "var(--muted)" }}>当前没有活跃或最近完成的现场。</p>}
    </section>
  </section>;
}
