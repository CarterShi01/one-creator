import { useEffect, useMemo, useState } from "react";
import type { AgentSession } from "@oc/contract/agent-records";
import type { DispatchAgent, DispatchMachine } from "@oc/contract/work-dispatch";
import { agentDisplayNames, whenLabel } from "@/query";
import { AccessibleTree, type AccessibleTreeRow } from "@/ui";
import { ActionIcon } from "@/ui/enterprise";

export function sessionBelongsTo(session: AgentSession, agent: DispatchAgent): boolean {
  return Boolean(session.agent && (session.agent.agent_key === agent.agent_key
    || (agent.client_id && session.agent.client_id === agent.client_id)));
}

function sessionMeta(session: AgentSession): string {
  if (session.status === "discovered") return "待归档";
  if (session.status === "pending") return "等你";
  if (session.status === "archived") return "已归档";
  return "不归档";
}

export function AgentResourceTree({ agents, machines, sessions, selectedMachine, selectedAgent, selectedSession, query,
  onOpenMachine, onOpenAgent, onOpenSession }: {
  readonly agents: readonly DispatchAgent[];
  readonly machines: readonly DispatchMachine[];
  readonly sessions: readonly AgentSession[];
  readonly selectedMachine: string;
  readonly selectedAgent: string;
  readonly selectedSession: string;
  readonly query: string;
  readonly onOpenMachine: (machine: string) => void;
  readonly onOpenAgent: (agent: string) => void;
  readonly onOpenSession: (agent: string, session: string) => void;
}) {
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => new Set(machines.map((machine) => `machine:${machine.machine}`)));
  useEffect(() => {
    if (!selectedAgent) return;
    const agent = agents.find((row) => row.agent_key === selectedAgent);
    setExpanded((current) => new Set([...current, `agent:${selectedAgent}`, ...(agent?.machine ? [`machine:${agent.machine}`] : ["group:direct"])]));
  }, [agents, selectedAgent, selectedSession]);

  const rows = useMemo(() => {
    const q = query.trim().toLocaleLowerCase();
    const result: AccessibleTreeRow[] = [];
    const displayNames = agentDisplayNames(agents);
    const sessionMatches = (session: AgentSession) => !q || `${session.title} ${session.summary} ${session.project ?? ""}`.toLocaleLowerCase().includes(q);
    const agentMatches = (agent: DispatchAgent) => !q || `${agent.label} ${agent.agent} ${agent.machine_label ?? ""}`.toLocaleLowerCase().includes(q);

    const addAgent = (agent: DispatchAgent, depth: number, parentMatched: boolean) => {
      const owned = sessions.filter((session) => sessionBelongsTo(session, agent));
      const ownMatch = agentMatches(agent);
      const visibleSessions = parentMatched || ownMatch ? owned : owned.filter(sessionMatches);
      if (q && !ownMatch && !parentMatched && !visibleSessions.length) return;
      const key = `agent:${agent.agent_key}`;
      const open = Boolean(q) || expanded.has(key) || agent.agent_key === selectedAgent;
      result.push({
        id: key, depth, label: displayNames.get(agent.agent_key) ?? (agent.label || agent.agent), expandable: owned.length > 0, expanded: open,
        selected: agent.agent_key === selectedAgent && !selectedSession,
        current: agent.agent_key === selectedAgent && !selectedSession ? "page" : undefined,
        icon: <ActionIcon name="bot" size={15} />, restorationKey: key,
        metadata: <span className="oc-tree-meta">{owned.length ? `${owned.length}` : agent.last_seen_at ? whenLabel(agent.last_seen_at) : "—"}</span>,
        dataAttributes: { "data-agent-row": agent.agent_key, ...(agent.registered === false ? { "data-registered": "false" } : {}) },
      });
      if (!open) return;
      for (const session of visibleSessions) result.push({
        id: `session:${encodeURIComponent(agent.agent_key)}:${encodeURIComponent(session.session_ref)}`, depth: depth + 1, label: session.title,
        ...(session.project ? { secondary: session.project } : {}), selected: session.session_ref === selectedSession,
        current: session.session_ref === selectedSession ? "page" : undefined,
        icon: <ActionIcon name={session.status === "archived" ? "circle-check" : "history"} size={14} />,
        metadata: <span className="oc-tree-meta" data-tone={session.status}>{sessionMeta(session)}</span>,
        restorationKey: `session:${session.session_ref}`,
        dataAttributes: { "data-session-row": session.session_ref },
      });
    };

    for (const machine of machines) {
      const members = agents.filter((agent) => agent.machine === machine.machine);
      const machineMatch = !q || `${machine.label} ${machine.machine}`.toLocaleLowerCase().includes(q);
      const hasDescendant = members.some((agent) => agentMatches(agent)
        || sessions.some((session) => sessionBelongsTo(session, agent) && sessionMatches(session)));
      if (q && !machineMatch && !hasDescendant) continue;
      const key = `machine:${machine.machine}`;
      const open = Boolean(q) || expanded.has(key) || machine.machine === selectedMachine
        || members.some((agent) => agent.agent_key === selectedAgent);
      result.push({
        id: key, depth: 0, label: machine.label, ...(machine.machine === machine.label ? {} : { secondary: machine.machine }),
        expandable: members.length > 0, expanded: open, selected: machine.machine === selectedMachine,
        current: machine.machine === selectedMachine ? "page" : undefined,
        icon: <ActionIcon name="monitor" size={15} />, restorationKey: key,
        metadata: <span className="oc-tree-meta" data-tone={machine.online ? "online" : "offline"}>{machine.online ? "在线" : "离线"}</span>,
        dataAttributes: { "data-machine-row": machine.machine },
      });
      if (open) for (const agent of members) addAgent(agent, 1, machineMatch);
    }

    const direct = agents.filter((agent) => !agent.machine);
    const directVisible = direct.filter((agent) => agentMatches(agent)
      || sessions.some((session) => sessionBelongsTo(session, agent) && sessionMatches(session)));
    if (directVisible.length) {
      result.push({ id: "group:direct", depth: 0, label: "直接接入", expandable: false, disabled: true,
        icon: <ActionIcon name="plug" size={15} />, className: "oc-agent-tree__machine" });
      for (const agent of directVisible) addAgent(agent, 1, !q);
    }
    return result;
  }, [agents, machines, sessions, selectedMachine, selectedAgent, selectedSession, query, expanded]);

  if (!rows.length) return <p className="oc-explorer__note">没有匹配的机器、Agent 或 Session。</p>;
  return <AccessibleTree rows={rows} label="Agent 资源" onSelect={(id) => {
    if (id.startsWith("machine:")) onOpenMachine(id.slice("machine:".length));
    else if (id.startsWith("agent:")) onOpenAgent(id.slice("agent:".length));
    else if (id.startsWith("session:")) {
      const parts = id.split(":");
      const agent = parts[1] ? decodeURIComponent(parts[1]) : "";
      const session = parts[2] ? decodeURIComponent(parts[2]) : "";
      if (agent && session) onOpenSession(agent, session);
    }
  }} onToggle={(id, open) => setExpanded((current) => {
    const next = new Set(current); if (open) next.add(id); else next.delete(id); return next;
  })} />;
}
