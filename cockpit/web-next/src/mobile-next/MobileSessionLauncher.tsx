import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ActiveSessionView, WorkspaceInstanceView } from "@oc/contract/runtime-center";
import { runtimeApi, runtimeQueries } from "@/query";
import { useMobileContext } from "./mobile-context";

function eligible(row: WorkspaceInstanceView): boolean {
  return row.eligible && row.verification === "bound"
    && row.lifecycle_state === "active" && row.availability === "available";
}

function manual(session: ActiveSessionView): boolean {
  return session.context.kind === "project"
    && ["manual", "manual_created", "manual_attached"].includes(session.context.origin)
    && session.category !== "completed";
}

function sessionLabel(session: ActiveSessionView): string {
  return session.title || session.context.project || session.workspace_name || "Codex 现场";
}

export function MobileSessionLauncher({ onChat }: { readonly onChat: () => void }) {
  const client = useQueryClient();
  const runtime = useQuery(runtimeQueries.center());
  const { setPending } = useMobileContext();
  const [open, setOpen] = useState(false);
  const [project, setProject] = useState("");
  const [workspaceRef, setWorkspaceRef] = useState("");
  const [agentRef, setAgentRef] = useState("");
  const workspaces = useQuery({ ...runtimeQueries.workspaces(project), enabled: open && Boolean(project) });
  const candidates = useMemo(() => (workspaces.data?.workspaces ?? []).filter(eligible), [workspaces.data?.workspaces]);
  const sessions = useMemo(() => (runtime.data?.sessions ?? []).filter(manual).slice(0, 5), [runtime.data?.sessions]);
  const projects = useMemo(() => runtime.data?.projects.filter((row) => row.session_ready) ?? [], [runtime.data?.projects]);
  const agents = useMemo(() => runtime.data?.resources.agents ?? [], [runtime.data?.resources.agents]);

  useEffect(() => {
    if (!open || project || !projects.length) return;
    setProject(projects.find((row) => row.project === "one-creator")?.project ?? projects[0]!.project);
  }, [open, project, projects]);
  useEffect(() => {
    setWorkspaceRef(candidates.length === 1 ? candidates[0]!.workspace_ref : "");
  }, [candidates, project]);
  useEffect(() => {
    if (!open || agentRef || !agents.length) return;
    const codex = agents.find((row) => row.harness?.startsWith("codex") || row.name?.toLowerCase().includes("codex"));
    setAgentRef((codex ?? agents[0]!).ref);
  }, [agentRef, agents, open]);

  const start = useMutation({
    mutationFn: () => runtimeApi.startProjectSession({
      project, workspace_ref: workspaceRef, provider_agent_ref: agentRef,
      idempotency_key: crypto.randomUUID(),
    }),
    onSuccess: (receipt) => {
      setPending({
        ref: receipt.site_ref, kind: "session",
        label: `${receipt.context.project} · ${agents.find((row) => row.ref === receipt.context.agent_ref)?.name ?? "Codex"}`,
        legacyHref: `/cockpit?v=workbench&workbench=execution&session=${encodeURIComponent(receipt.session.ref)}&project=${encodeURIComponent(receipt.context.project)}&entry=runtime.live`,
      });
      setOpen(false); onChat();
      void client.invalidateQueries({ queryKey: ["runtime", "center"] });
    },
  });

  const continueSession = (session: ActiveSessionView) => {
    setPending({
      ref: `session://omnigent/${session.ref}`, kind: "session", label: sessionLabel(session),
      legacyHref: `/cockpit?v=workbench&workbench=execution&session=${encodeURIComponent(session.ref)}${session.context.project ? `&project=${encodeURIComponent(session.context.project)}` : ""}&entry=runtime.live`,
    });
    onChat();
  };

  if (runtime.isPending) return <section className="oc-mobile-next__session-launcher" aria-busy="true"><span>SHARED SESSION</span><p>正在读取 PC Web 共用的工作现场…</p></section>;
  if (runtime.isError) return <section className="oc-mobile-next__session-launcher" role="alert"><span>SHARED SESSION</span><p>工作现场暂时不可达。</p><button type="button" onClick={() => void runtime.refetch()}>重新读取</button></section>;

  return <section className="oc-mobile-next__session-launcher" aria-label="共享 Codex 工作现场">
    <header><div><span>SHARED SESSION</span><h2>Codex 工作现场</h2><p>和 PC Web 共用同一个 Omnigent Session；手机发起后，电脑上也能继续。</p></div><button type="button" onClick={() => { start.reset(); setOpen((value) => !value); }}>{open ? "取消" : "＋ 新建"}</button></header>
    {sessions.length ? <div className="oc-mobile-next__session-list">{sessions.map((session) => <article key={session.ref} data-state={session.category}>
      <div><small>{session.context.project ?? "临时现场"} · {session.agent_name ?? session.harness ?? "Agent"}</small><strong>{sessionLabel(session)}</strong><span>{session.category === "waiting_human" ? "等待你" : session.category === "running" ? "运行中" : session.category === "failed" ? "需要处理" : "可继续"} · {session.machine_name ?? session.machine_ref ?? "机器未知"}</span></div>
      <button type="button" onClick={() => continueSession(session)}>继续指挥</button>
    </article>)}</div> : <p className="oc-mobile-next__session-empty">还没有可继续的交互现场。可直接从手机新建，不需要先在终端运行 <code>oc agent</code>。</p>}
    {open ? <form className="oc-mobile-next__session-form" onSubmit={(event: FormEvent) => { event.preventDefault(); start.mutate(); }}>
      <label>Project<select required value={project} onChange={(event) => { setProject(event.target.value); setWorkspaceRef(""); }}><option value="">选择 Project</option>{projects.map((row) => <option key={row.project} value={row.project}>{row.project}</option>)}</select></label>
      <label>Workspace<select required disabled={!project || workspaces.isPending} value={workspaceRef} onChange={(event) => setWorkspaceRef(event.target.value)}><option value="">{workspaces.isPending ? "正在读取…" : candidates.length ? "选择 Workspace" : "没有可用 Workspace"}</option>{candidates.map((row) => <option key={row.workspace_ref} value={row.workspace_ref}>{row.workspace} · {row.machine_ref.replace(/^machine:\/\//, "")}</option>)}</select></label>
      <label>Agent<select required value={agentRef} onChange={(event) => setAgentRef(event.target.value)}><option value="">选择 Agent</option>{agents.map((row) => <option key={row.ref} value={row.ref}>{row.name ?? row.ref}{row.harness ? ` · ${row.harness}` : ""}</option>)}</select></label>
      {start.isError ? <p className="oc-mobile-next__warning" role="alert">{start.error instanceof Error ? start.error.message : "无法创建工作现场"}</p> : null}
      <button type="submit" disabled={start.isPending || !project || !workspaceRef || !agentRef}>{start.isPending ? "正在连接 core Host…" : "创建并去对话"}</button>
    </form> : null}
  </section>;
}
