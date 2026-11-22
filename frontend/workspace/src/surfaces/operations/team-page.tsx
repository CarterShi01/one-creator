import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { parseTeamGraphVersion, type TeamCandidateMember, type TeamGraphVersion } from "@oc/contract/team-tree";
import { invalidateAfterReceipt, operationsApi, operationsQueries, queryKeys, useSeen } from "@/query";
import type { ActionTarget } from "@/query";
import { registerDirectActions, ResourceEmpty, ResourcePage } from "../resource";
import type { DirectActionContext, DirectActionHandler } from "../resource";
import { DisclosurePath, ProcedureDocument, ToolInputContract } from "./capability-detail";
import { buildTeamGraph, type TeamGraphMember, type TeamGraphNode } from "./team-graph";
import "./team-page.css";

/**
 * 团队 on the resource template (design 5.4). The collection lists the
 * members in three groups — 培养中 (candidates a pending draft would add),
 * 我沉淀的 (members an approved draft added) and 内置 — with a filter. It reads
 * only `GET /v1/team/roster`: the server says each member's origin. One member
 * opens as 概况 + 正文与能力 + 历史版本; only then the served Team tree is read
 * for its body and capabilities. Team drafts wait in the Review rail and are
 * approved through the single decide path.
 */

type Group = "candidate" | "captured" | "builtin";
const GROUP_LABEL: Readonly<Record<Group, string>> = { candidate: "培养中", captured: "我沉淀的", builtin: "内置" };

interface Member {
  /** The profile name: the member's stable key (`obj=role:<name>`, drafts, Review cards). */
  readonly name: string;
  /** What the accepted graph calls it now (a renamed Role keeps its profile name). */
  readonly title: string;
  readonly group: Group;
  readonly description: string;
  readonly hand: string;
  readonly division: string;
  /** Declared connectors: external tools suggested to go with this member. */
  readonly tools: readonly string[];
  readonly version?: TeamGraphVersion;
  readonly node?: TeamGraphNode;
  readonly candidate?: TeamCandidateMember;
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String) : [];
}

/** One `roles[]` row of `GET /v1/team/roster` as a member of its origin's group. */
function rosterMember(row: Readonly<Record<string, unknown>>): Member | null {
  const name = typeof row.name === "string" ? row.name : "";
  if (!name) return null;
  let version: TeamGraphVersion | undefined;
  try { version = row.graph_version == null ? undefined : parseTeamGraphVersion(row.graph_version); } catch { version = undefined; }
  return {
    name, title: typeof row.title === "string" && row.title ? row.title : name,
    group: row.origin === "captured" ? "captured" : "builtin",
    description: typeof row.description === "string" ? row.description : "",
    hand: typeof row.hand === "string" ? row.hand : "", division: typeof row.division === "string" ? row.division : "",
    tools: strings(row.mcp), ...(version ? { version } : {}),
  };
}

function versionOf(member: Member): TeamGraphVersion | undefined {
  const profile = member.node?.portalRole;
  return profile && "graph_version" in profile && profile.graph_version ? profile.graph_version : member.version;
}

function memberHref(name: string): string {
  return `/cockpit?${new URLSearchParams({ v: "team", obj: `role:${name}` }).toString()}`;
}

function failure(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

/** `oc.team-graph-draft/1`: the one draft body the managed Team applies. */
function updateDraftBody(name: string, description: string, instructions: string): string {
  const block = instructions.replace(/\r\n/g, "\n").split("\n").map((line) => `  ${line}`).join("\n");
  return `schema: oc.team-graph-draft/1\nop: update_profile\nprofile: ${name}\ndescription: ${JSON.stringify(description)}\ninstructions: |\n${block}\n`;
}

// ---- collection -------------------------------------------------------------------

function MemberGroups({ members, query, selected, narrow, onOpen }: {
  readonly members: readonly Member[]; readonly query: string; readonly selected: string; readonly narrow: boolean;
  readonly onOpen: (name: string) => void;
}) {
  const q = query.trim().toLocaleLowerCase();
  const visible = members.filter((member) => !q || `${member.name} ${member.title} ${member.description} ${member.node?.searchText ?? ""}`.toLocaleLowerCase().includes(q));
  if (!visible.length) return <p className="oc-resource-muted">没有匹配的成员。</p>;
  return <div className="oc-team-groups" data-narrow={narrow || undefined}>
    {(["candidate", "captured", "builtin"] as const).map((group) => {
      const rows = visible.filter((member) => member.group === group);
      if (!rows.length) return null;
      return <section key={group} aria-label={GROUP_LABEL[group]}>
        <h2>{GROUP_LABEL[group]} · {rows.length}</h2>
        <ul>{rows.map((member) => <li key={member.name}>
          <button type="button" data-member-row={member.name} aria-current={member.name === selected || undefined} onClick={() => onOpen(member.name)}>
            <strong>{member.title}</strong>{narrow ? null : <span>{member.description || "还没有写职责"}</span>}
          </button>
        </li>)}</ul>
      </section>;
    })}
  </div>;
}

// ---- object -----------------------------------------------------------------------

function Capability({ member }: { readonly member: TeamGraphMember }) {
  return <details className="oc-team-capability">
    <summary><span>{member.kind === "skill" ? "做法" : member.kind === "tool" ? "工具" : "连接"}</span><strong>{member.name}</strong><small>{member.description || "没有写说明"}</small></summary>
    {member.kind === "skill" ? member.instructions ? <ProcedureDocument value={member.instructions} />
      : <p className="oc-resource-muted">这里只公开了它的摘要。</p> : null}
    {member.kind === "tool" ? <><DisclosurePath kind="tool" /><ToolInputContract {...(member.inputSchema ? { schema: member.inputSchema } : {})} /></> : null}
  </details>;
}

function MemberHistory({ nodeId }: { readonly nodeId: string }) {
  const client = useQueryClient();
  const node = useQuery({
    queryKey: [...queryKeys.operations.all, "node-history", nodeId] as const, enabled: Boolean(nodeId), retry: false,
    queryFn: ({ signal }) => operationsApi.nodeHistory(nodeId, signal),
  });
  const graph = useQuery({
    queryKey: [...queryKeys.operations.all, "graph-history"] as const, enabled: Boolean(nodeId), retry: false,
    queryFn: ({ signal }) => operationsApi.graphHistory(100, signal),
  });
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [asking, setAsking] = useState("");
  const revert = (revision: string, number: number) => {
    setBusy(revision); setMessage("");
    void operationsApi.graphRevert(revision, `退回成员到第 ${number} 版`, [nodeId])
      .then(async () => {
        await invalidateAfterReceipt([queryKeys.operations.all, queryKeys.space.all]);
        await client.invalidateQueries({ queryKey: queryKeys.operations.teamTree() });
        setMessage("已退回。");
      }, (error: unknown) => setMessage(failure(error, "没有退回，请重试。")))
      .finally(() => { setBusy(""); setAsking(""); });
  };
  if (!nodeId) return <p className="oc-resource-muted">这个成员还没有版本记录。</p>;
  if (node.isPending) return <p className="oc-resource-muted">正在读取版本…</p>;
  if (node.isError && !node.data) return <p role="alert">版本记录暂时读不到。</p>;
  const details = new Map((graph.data?.revisions ?? []).map((row) => [row.revision, row]));
  const revisions = [...node.data.revisions].reverse();
  const current = revisions[0];
  return <>
    <ol className="oc-team-history">{revisions.map((revision, index) => {
      const row = details.get(revision);
      return <li key={revision} data-revision={revision}>
        <strong>第 {revisions.length - index} 版</strong>
        <span>{row?.reason || (index === revisions.length - 1 ? "最初的样子" : "改动")}</span>
        {revision === current ? <small>当前</small>
          : asking === revision ? <span className="oc-team-history__confirm">退回后这个成员回到这一版的样子。
            <button type="button" className="danger" disabled={Boolean(busy)} onClick={() => revert(revision, revisions.length - index)}>退回</button>
            <button type="button" onClick={() => setAsking("")}>取消</button></span>
          : <button type="button" disabled={Boolean(busy)} onClick={() => setAsking(revision)}>退回到这一版</button>}
      </li>;
    })}</ol>
    {message ? <p role="status">{message}</p> : null}
  </>;
}

function MemberObject({ member, loading }: { readonly member: Member; readonly loading: boolean }) {
  const node = member.node;
  const version = versionOf(member);
  const capabilities = node?.members ?? [];
  return <article className="oc-team-object" aria-labelledby="team-member-title">
    <header className="oc-team-object__head">
      <div className="oc-team-object__title">
        <h1 id="team-member-title" tabIndex={-1} data-restoration-key="surface-title">{member.title}</h1>
        {member.title !== member.name ? <small>成员 {member.name}</small> : null}
        <span className="oc-team-chip" data-group={member.group}>{GROUP_LABEL[member.group]}</span>
      </div>
      <dl className="oc-team-facts">
        <div><dt>职责</dt><dd>{member.description || "还没有写职责"}</dd></div>
        {node?.description && node.description !== member.description ? <div><dt>什么时候用</dt><dd>{node.description}</dd></div> : null}
        <div><dt>来源</dt><dd>{member.group === "builtin" ? "OC 内置" : member.group === "captured" ? "你批准的草案" : "等你在 Review 里决定的草案"}</dd></div>
        {member.hand ? <div><dt>由谁来做</dt><dd>{member.hand}{member.division ? ` · ${member.division}` : ""}</dd></div> : null}
        {member.tools.length ? <div><dt>建议配套的外部工具</dt><dd>{member.tools.join("、")}<small>由你的 Agent 自己接入</small></dd></div> : null}
        {version ? <div><dt>版本</dt><dd>修订 {version.revision}</dd></div> : null}
      </dl>
    </header>
    <section className="oc-team-section" aria-labelledby="team-body-title">
      <h2 id="team-body-title">正文与能力</h2>
      {member.candidate ? <p className="oc-resource-muted">它还在培养中：草案「{member.candidate.title}」通过后成为正式成员。</p>
        : loading ? <p className="oc-resource-muted" aria-busy="true">正在读取正文…</p>
        : node?.instructions ? <ProcedureDocument value={node.instructions} /> : <p className="oc-resource-muted">这里只公开了它的摘要。</p>}
      {capabilities.length ? <div className="oc-team-capabilities">{capabilities.map((item) => <Capability key={item.id} member={item} />)}</div>
        : member.candidate || loading ? null : <p className="oc-resource-muted">还没有挂上能力。</p>}
    </section>
    {member.candidate ? null : <section className="oc-team-section" id="team-history" tabIndex={-1} aria-labelledby="team-history-title">
      <h2 id="team-history-title">历史版本</h2>
      <MemberHistory nodeId={version?.node_id ?? ""} />
    </section>}
  </article>;
}

// ---- direct actions ------------------------------------------------------------------

function EditForm({ member, onDone }: { readonly member: Member; readonly onDone: (text?: string) => void }) {
  const node = member.node;
  const [description, setDescription] = useState(member.description);
  const [instructions, setInstructions] = useState(node?.instructions ?? "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return <form className="oc-team-form" onSubmit={(event) => {
    event.preventDefault();
    if (!description.trim() || !instructions.trim()) return;
    setBusy(true); setError("");
    void operationsApi.createDraft({
      kind: "role", target_scope: "role", name: member.name, title: `修改「${member.name}」`,
      reason: reason.trim() || "在团队页里编辑", body: updateDraftBody(member.name, description.trim(), instructions),
    }).then(async () => {
      await invalidateAfterReceipt([queryKeys.operations.all, queryKeys.space.all]);
      onDone("已提交草案，在右侧 Review 里决定。");
    }, (reason: unknown) => { setError(failure(reason, "草案没有提交，请重试。")); setBusy(false); });
  }}>
    <p>改动不会马上生效：提交后成为一份草案，你在 Review 里 Accept 后才生效。</p>
    <label>职责<input required maxLength={400} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
    <label>正文<textarea required rows={14} value={instructions} onChange={(event) => setInstructions(event.target.value)}
      placeholder="在什么情况下、怎么做、为什么" /></label>
    <label>为什么改<input value={reason} maxLength={200} onChange={(event) => setReason(event.target.value)} placeholder="可选" /></label>
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" className="primary" disabled={busy}>{busy ? "正在提交…" : "提交草案"}</button>
      <button type="button" onClick={() => onDone()}>取消</button></div>
  </form>;
}

// ---- page ------------------------------------------------------------------------------

export function TeamPage({ route, onNavigate }: {
  readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  // Everything in the Team area shares one "an Agent changed something" dot.
  useSeen("team", "oc-app://team");
  const raw = route.params.obj ?? "";
  const name = raw.startsWith("role:") ? raw.slice("role:".length) : "";
  // The collection reads the roster only; the served tree is read for an open member.
  const roster = useQuery({ queryKey: queryKeys.operations.roster(), queryFn: ({ signal }) => operationsApi.roster(signal), staleTime: 10_000, retry: false });
  const tree = useQuery({ ...operationsQueries.teamTree(), enabled: Boolean(name) });
  const model = useMemo(() => tree.data ? buildTeamGraph(tree.data) : null, [tree.data]);

  const members = useMemo<readonly Member[]>(() => {
    const rows: Member[] = (roster.data?.roles ?? []).map(rosterMember).filter((row): row is Member => row !== null);
    const known = new Set(rows.map((row) => row.name));
    for (const candidate of roster.data?.candidates ?? []) {
      if (!known.has(candidate.name)) rows.push({ name: candidate.name, title: candidate.name, candidate, description: candidate.description,
        hand: candidate.hand, division: "", tools: [], group: "candidate" });
    }
    return rows.sort((a, b) => a.title.localeCompare(b.title));
  }, [roster.data]);

  const listed = members.find((member) => member.name === name);
  // The accepted graph names the member's node (a renamed Role keeps its profile name).
  const node = listed && !listed.candidate ? model?.nodes.find((item) => item.kind === "role"
    && (item.portalRole?.name ?? item.label) === listed.name) : undefined;
  const selected = listed && node ? { ...listed, title: node.label, node } : listed;
  const target: ActionTarget | undefined = name ? { kind: "member", id: name, title: selected?.title ?? name } : undefined;

  const live = useRef({ selected });
  live.current = { selected };
  useEffect(() => {
    const current = (context: DirectActionContext) => {
      const { selected: member } = live.current;
      if (!member || member.candidate) {
        context.notify(member?.candidate ? "培养中的成员先在 Review 里决定草案，通过后才能编辑。" : "先在左侧选中一个成员。", true);
        return null;
      }
      return member;
    };
    const handlers: Record<string, DirectActionHandler> = {
      "team.edit": (context) => {
        const member = current(context);
        if (!member) return;
        context.open(`编辑「${member.title}」`, (close) => <EditForm member={member}
          onDone={(text) => { close(); if (text) context.notify(text); }} />);
      },
      "team.history": (context) => {
        if (!current(context)) return;
        const section = document.getElementById("team-history");
        section?.scrollIntoView({ block: "start", behavior: "smooth" });
        section?.focus({ preventScroll: true });
      },
    };
    return registerDirectActions("team", handlers);
  }, []);

  const query = route.params.q ?? "";
  const setQuery = (value: string) => {
    const params = new URLSearchParams({ v: "team" });
    if (name) params.set("obj", `role:${name}`);
    if (value) params.set("q", value);
    window.history.replaceState(null, "", `/cockpit?${params.toString()}`);
    window.dispatchEvent(new Event("cockpit-route-change"));
  };
  const counts = (["candidate", "captured", "builtin"] as const).map((group) => `${members.filter((member) => member.group === group).length} 个${GROUP_LABEL[group]}`);

  const loading = roster.isPending;
  const failed = roster.isError && !roster.data ? failure(roster.error, "团队目录暂时读不到。") : "";
  const list = failed ? <div role="alert" className="oc-team-state"><h2>团队目录暂时读不到</h2><p>{failed}</p>
    <button type="button" onClick={() => { void roster.refetch(); }}>重新读取</button></div>
    : loading ? <p className="oc-resource-muted" aria-busy="true">正在读取团队…</p>
    : !members.length ? <ResourceEmpty title="团队里还没有成员" />
    : <MemberGroups members={members} query={query} selected={name} narrow={Boolean(name)} onOpen={(next) => onNavigate(memberHref(next))} />;

  const collection = name
    ? <div className="oc-team-narrow">
      <button type="button" className="quiet" onClick={() => onNavigate("/cockpit?v=team")}>← 整个团队</button>
      <input type="search" aria-label="搜索成员" placeholder="搜索" value={query} onChange={(event) => setQuery(event.target.value)} />
      {list}
    </div>
    : <section className="oc-team-collection" aria-labelledby="team-collection-title">
      <header>
        <h1 id="team-collection-title" tabIndex={-1} data-restoration-key="surface-title">团队</h1>
        <span>{loading ? "" : counts.join(" · ")}</span>
        <input type="search" aria-label="搜索成员" placeholder="搜索成员" value={query} onChange={(event) => setQuery(event.target.value)} />
      </header>
      {list}
    </section>;

  const object = !name ? null
    : selected ? <MemberObject member={selected} loading={!selected.candidate && tree.isPending} />
    : loading ? <p className="oc-team-state oc-resource-muted" aria-busy="true">正在读取成员…</p>
    : <div className="oc-team-state" role="alert"><p>找不到这个成员，它可能已被改名或移除。</p>
      <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>回到整个团队</button></div>;

  return <ResourcePage module="team" target={target} label="团队" onNavigate={onNavigate}
    scope={selected?.title ?? (name || "整个团队")} collection={collection} object={object} />;
}
