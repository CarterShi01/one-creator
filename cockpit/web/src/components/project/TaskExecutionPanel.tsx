import { useCallback, useEffect, useState } from "react";
import type { ProjectTask } from "../../../../contract/task";
import type { SessionCandidatePage, TaskExecutionView } from "../../../../contract/task-execution";
import { attachTaskSession, changeAttemptControl, createManualTaskSession, fetchSessionCandidates,
  fetchTaskExecution, releaseTaskSession } from "../../api";
import { navigateWithParams } from "../../url";
import { RouteLink } from "../RouteLink";
import { RefLink } from "../RefLink";

const runtimeResourceRoute = (ref: string) => ({
  v: "workbench", workbench: "center", runtime_resource: ref,
});

function openSession(sessionRef: string, binding?: { project: string; task_id: string;
  origin: string }) {
  navigateWithParams({
    v: "workbench", workbench: "execution", session: sessionRef,
    project: binding?.project ?? null,
    task: binding?.task_id ?? null,
    origin: binding?.origin ?? null,
  });
}

export function TaskExecutionPanel({ task }: { task: ProjectTask }) {
  const [view, setView] = useState<TaskExecutionView | null>(null);
  const [candidates, setCandidates] = useState<SessionCandidatePage | null>(null);
  const [agent, setAgent] = useState("");
  const [candidate, setCandidate] = useState("");
  const [dispatch, setDispatch] = useState(false);
  const [createRequestId, setCreateRequestId] = useState(() => crypto.randomUUID());
  const [attachRequestId, setAttachRequestId] = useState(() => crypto.randomUUID());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const refresh = useCallback(async () => {
    setError(null);
    try {
      const next = await fetchTaskExecution(task.project, task.id);
      setView(next);
      if (!agent && next.resources.agents[0]) setAgent(next.resources.agents[0].ref);
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }, [task.project, task.id, agent]);
  useEffect(() => { setView(null); setCandidates(null); void refresh(); }, [task.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const mutate = async (operation: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await operation(); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { setBusy(false); }
  };
  const discover = async () => {
    setBusy(true); setError(null);
    try {
      const page = await fetchSessionCandidates(task.project, task.id);
      setCandidates(page);
      const first = page.sessions.find((row) => row.selectable);
      if (first) setCandidate(first.ref);
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { setBusy(false); }
  };
  return <section className="grid gap-3 border-t pt-3" style={{ borderColor: "var(--line)" }}>
    <div className="flex items-center justify-between gap-2">
      <div><span className="oc-eyebrow">Task execution</span><h4 className="m-0 mt-1 text-sm">工作 Session</h4></div>
      <button type="button" className="oc-btn" onClick={() => void refresh()}>刷新</button>
    </div>
    {error && <p role="alert" className="m-0 text-sm" style={{ color: "var(--crit)" }}>{error}</p>}
    {!view && !error && <p className="m-0 text-sm">正在读取执行关系…</p>}
    {view?.partial && <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>执行服务部分不可用，Task 本身仍可操作。</p>}
    {view?.bindings.map((join) => <article className="rounded-md border p-3" key={join.binding.binding_id}
      style={{ borderColor: "var(--line)" }}>
      <div className="flex flex-wrap items-center gap-2">
        <strong className="min-w-0 flex-1 truncate">{join.session?.title ?? "Session 现场"}</strong>
        <span className="oc-tag">{join.binding.origin}</span>
        <span className="oc-tag">{join.session?.status ?? join.availability ?? "unknown"}</span>
      </div>
      <p className="m-0 mt-2 text-xs" style={{ color: "var(--muted)" }}>
        Agent {join.session?.agent_ref ?? join.binding.provider_agent_ref
          ? <RouteLink route={runtimeResourceRoute((join.session?.agent_ref ?? join.binding.provider_agent_ref)!)}>
              {join.session?.agent_ref ?? join.binding.provider_agent_ref}
            </RouteLink>
          : "—"} · Host {join.session?.host_ref
            ? <RouteLink route={runtimeResourceRoute(join.session.host_ref)}>{join.session.host_ref}</RouteLink>
            : "—"}
        {join.usage?.total_tokens != null ? ` · ${join.usage.total_tokens} tokens` : ""}
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className="oc-btn action-primary"
          onClick={() => openSession(join.binding.provider_session_ref, join.binding)}>打开相关 Session</button>
        {join.binding.origin !== "automation" && <button type="button" className="oc-btn" disabled={busy}
          onClick={() => void mutate(() => releaseTaskSession(join.binding.binding_id, join.binding.revision))}>
          解除关联
        </button>}
      </div>
    </article>)}
    {view && !view.bindings.length && <p className="m-0 text-sm" style={{ color: "var(--muted)" }}>这个 Task 尚未关联 Session。</p>}
    {task.execution.mode === "manual" && view && <div className="grid gap-3 md:grid-cols-2">
      <div className="rounded-md border p-3" style={{ borderColor: "var(--line)" }}>
        <strong className="text-sm">新建工作 Session</strong>
        <label className="mt-2 grid gap-1 text-xs">Agent
          <select value={agent} onChange={(event) => setAgent(event.target.value)}>
            {view.resources.agents.map((row) => <option key={row.ref} value={row.ref}>{row.name ?? row.ref}</option>)}
          </select>
        </label>
        <label className="mt-2 flex items-center gap-2 text-xs">
          <input type="checkbox" checked={dispatch} onChange={(event) => setDispatch(event.target.checked)} />
          用 Task 内容开始（会立即调用模型）
        </label>
        {dispatch && <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded border p-2 text-[11px]"
          style={{ borderColor: "var(--line)", background: "var(--surface)" }}>
          {`Task: ${task.title}\nReference: ${task.ref}\nContext: ${task.ref}/context${task.description ? `\n\n${task.description}` : ""}${task.dependencies.length ? `\n\nCompleted dependencies: ${task.dependencies.join(", ")}` : ""}`}
        </pre>}
        <button type="button" className="oc-btn action-primary mt-2" disabled={busy || !agent}
          onClick={() => void mutate(async () => {
            const result = await createManualTaskSession(task.project, task.id, {
              request_id: createRequestId, provider_agent_ref: agent, dispatch_initial: dispatch,
            }) as { session?: { ref?: string }; binding?: { provider_session_ref?: string } };
            setCreateRequestId(crypto.randomUUID());
            openSession(String(result.session?.ref ?? result.binding?.provider_session_ref ?? ""), {
              project: task.project, task_id: task.id, origin: "manual_created",
            });
            return result;
          })}>创建并打开</button>
        <p className="m-0 mt-2 text-[11px]" style={{ color: "var(--muted)" }}>默认只创建空 Session，不产生模型调用。</p>
      </div>
      <div className="rounded-md border p-3" style={{ borderColor: "var(--line)" }}>
        <strong className="text-sm">关联已有 Session</strong>
        {!candidates && <button type="button" className="oc-btn mt-2" disabled={busy} onClick={() => void discover()}>读取可关联 Session</button>}
        {candidates && <>
          <select className="mt-2 w-full" value={candidate} onChange={(event) => setCandidate(event.target.value)}>
            <option value="">选择 Session</option>
            {candidates.sessions.map((row) => <option key={row.ref} value={row.ref} disabled={!row.selectable}>
              {row.title ?? row.ref} · {row.status}{row.selectable ? "" : " · 已关联"}
            </option>)}
          </select>
          <button type="button" className="oc-btn action-primary mt-2" disabled={busy || !candidate}
            onClick={() => void mutate(() => attachTaskSession(task.project, task.id, {
              request_id: attachRequestId, provider_session_ref: candidate,
            }).then((result) => { setAttachRequestId(crypto.randomUUID()); return result; }))}>关联 Session</button>
        </>}
      </div>
    </div>}
    {task.execution.mode === "automatic" && view && <div className="grid gap-2">
      <p className="m-0 text-xs">Task Hand：{task.execution.hand
        ? <RouteLink route={runtimeResourceRoute(`hand:${task.execution.hand}`)}>{task.execution.hand} →</RouteLink>
        : "未指定"}</p>
      {view.attempts.map((attempt) => <div className="rounded-md border p-2 text-xs" key={attempt.attempt_id}
        style={{ borderColor: "var(--line)" }}>
        Attempt {attempt.attempt_id.slice(-8)} · {attempt.resolved_hand
          ? <RouteLink route={runtimeResourceRoute(`hand:${attempt.resolved_hand}`)}>{attempt.resolved_hand}</RouteLink>
          : "—"} · Runner {attempt.runner_ref
            ? <RouteLink route={runtimeResourceRoute(attempt.runner_ref)}>{attempt.runner_ref}</RouteLink>
            : "legacy"}
        <br/>Machine {attempt.resolved_machine_ref
          ? <RefLink refItem={{ label: attempt.resolved_machine_ref, href: attempt.resolved_machine_ref }} />
          : "—"} · Agent {attempt.resolved_agent_ref
            ? <RouteLink route={runtimeResourceRoute(attempt.resolved_agent_ref)}>{attempt.resolved_agent_ref}</RouteLink>
            : "—"}
        <br/>Prefect {attempt.prefect_flow_run_ref} · {attempt.control_mode}
        <div className="mt-2 flex gap-2">
          {attempt.control_mode === "automation_control" && <button type="button" className="oc-btn" disabled={busy}
            onClick={() => void mutate(() => changeAttemptControl(attempt.attempt_id, "takeover", attempt.control_revision))}>
            人工接管
          </button>}
          {attempt.control_mode === "human_control" && <button type="button" className="oc-btn" disabled={busy}
            onClick={() => void mutate(() => changeAttemptControl(attempt.attempt_id, "return", attempt.control_revision))}>
            交还自动运行
          </button>}
        </div>
      </div>)}
    </div>}
  </section>;
}
