import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { parseTeamGraphVersion, type TeamCandidateMember, type TeamGraphVersion } from "@oc/contract/team-tree";
import {
  invalidateAfterReceipt, lastActivityBy, memberFacts, operationsApi, operationsQueries, queryKeys, rankMembers, usageBySubject, usageQueries,
  useSeen, waitingBy,
} from "@/query";
import type { ActionTarget } from "@/query";
import { AccessibleTree, ComboBox, Skeleton, type AccessibleTreeRow } from "@/ui";
import { ActionIcon } from "@/ui/enterprise";
import { CollectionGrid, registerDirectActions, ResourceCard, ResourceEmpty, ResourcePage, useReportView, useResourcePage } from "../resource";
import type { DirectActionContext, DirectActionHandler, ExplorerSpec } from "../resource";
import { DisclosurePath, ProcedureDocument, ToolInputContract } from "./capability-detail";
import { buildTeamGraph, type TeamGraphMember, type TeamGraphNode } from "./team-graph";
import { ShareDraftForm } from "../user-center/share-draft-form";
import { shareDraftHref } from "@/query/sharing-model";
import "./team-page.css";

/**
 * 团队 on the resource template (resource-experience spec 7.2). The first
 * screen is a card wall of members, candidates and members with drafts first,
 * then by recent change; it reads only `GET /v1/team/roster` (the server says
 * each member's origin). One member opens beside the explorer — members by
 * origin, nested under their parent member where the accepted Team tree has
 * one — as 概况 + 正文与能力 + 历史版本; only then the served Team tree is
 * read. Team drafts wait in the Review rail and are approved through the
 * single decide path.
 */

type Group = "candidate" | "captured" | "builtin";
const GROUP_LABEL: Readonly<Record<Group, string>> = { candidate: "培养中", captured: "我沉淀的", builtin: "内置" };
const GROUP_TONE: Readonly<Record<Group, string>> = { captured: "ok", builtin: "idle", candidate: "attention" };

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

function teamHref(group: string): string {
  const params = new URLSearchParams({ v: "team" });
  if (group) params.set("group", group);
  return `/cockpit?${params.toString()}`;
}

/** The first screen: every member as a card, ranked (spec 5.1); 加载更多 past 24. */
function MemberWall({ members, group, onOpen }: {
  readonly members: readonly Member[]; readonly group: string; readonly onOpen: (name: string) => void;
}) {
  const page = useResourcePage();
  const visible = useMemo(() => members.filter((member) => !group || member.group === group), [members, group]);
  const drafts = useMemo(() => waitingBy(page?.review ?? [], "member"), [page?.review]);
  const last = useMemo(() => lastActivityBy(page?.activity ?? [], "member"), [page?.activity]);
  const usageRead = useQuery(usageQueries.byPrefix("team://role/"));
  const usage = useMemo(() => usageBySubject(usageRead.data), [usageRead.data]);
  const ranked = useMemo(() => rankMembers(visible.map((member) => ({
    name: member.name, candidate: member.group === "candidate", drafts: member.group === "candidate" ? 0 : drafts.get(member.name) ?? 0,
    last: last.get(member.name) ?? null, usage: usage.get(`team://role/${member.name}`),
  }))), [visible, drafts, last, usage]);
  const byName = useMemo(() => new Map(visible.map((member) => [member.name, member] as const)), [visible]);
  if (!visible.length) return <div className="oc-collection"><p className="oc-resource-muted">这一类里还没有成员。</p></div>;
  return <CollectionGrid memoryKey={`team:${group}`} order={ranked.order} settled={Boolean(page) && !usageRead.isPending} label="全部成员"
    heading={<>全部成员<small>需要你处理的在前，其余按最近改动</small></>}
    renderCard={(name) => {
      const member = byName.get(name)!;
      return <ResourceCard initial={member.title} title={member.title} href={memberHref(name)} onOpen={() => onOpen(name)}
        state={{ label: GROUP_LABEL[member.group], tone: member.group === "candidate" ? "attention" : member.group === "builtin" ? "muted" : undefined }}
        summary={member.description || "还没有写职责"} rank={ranked.ranks.get(name)} data={{ "data-member-row": name }} />;
    }} />;
}

/**
 * The explorer's tree: members by origin; inside an origin, a member whose
 * accepted node has a parent member hangs under it. Members without one stay
 * at the origin's top level (no organisation is made up for them).
 */
function MemberTree({ members, model, selected, query, onOpen }: {
  readonly members: readonly Member[]; readonly model: ReturnType<typeof buildTeamGraph> | null;
  readonly selected: string; readonly query: string; readonly onOpen: (name: string) => void;
}) {
  const [closed, setClosed] = useState<ReadonlySet<string>>(() => new Set());
  const q = query.trim().toLocaleLowerCase();
  const visible = members.filter((member) => !q || `${member.name} ${member.title} ${member.description}`.toLocaleLowerCase().includes(q));
  // Parent member by name, from the accepted graph (role nodes only).
  const parentOf = new Map<string, string>();
  if (model) {
    const nameOf = (id: string) => {
      const node = model.byId.get(id);
      return node && node.kind === "role" ? node.portalRole?.name ?? node.label : "";
    };
    for (const node of model.nodes) {
      if (node.kind !== "role") continue;
      const parent = node.parentIds.map(nameOf).find(Boolean);
      if (parent) parentOf.set(node.portalRole?.name ?? node.label, parent);
    }
  }
  const rows: AccessibleTreeRow[] = [];
  for (const group of ["candidate", "captured", "builtin"] as const) {
    const inGroup = visible.filter((member) => member.group === group);
    if (!inGroup.length) continue;
    const id = `group:${group}`;
    const open = q ? true : !closed.has(id);
    rows.push({ id, depth: 0, label: GROUP_LABEL[group], expandable: true, expanded: open, metadata: <span className="oc-tree-meta">{inGroup.length}</span>,
      icon: <ActionIcon name={open ? "folder-open" : "folder"} size={15} />, className: "oc-team-tree__group" });
    if (!open) continue;
    const names = new Set(inGroup.map((member) => member.name));
    const children = new Map<string, Member[]>();
    const roots: Member[] = [];
    for (const member of inGroup) {
      const parent = parentOf.get(member.name);
      if (parent && names.has(parent) && parent !== member.name) {
        if (!children.has(parent)) children.set(parent, []);
        children.get(parent)!.push(member);
      } else roots.push(member);
    }
    const visit = (list: readonly Member[], depth: number, seen: ReadonlySet<string>) => {
      for (const member of list) {
        if (seen.has(member.name)) continue;
        const rowId = `member:${member.name}`;
        rows.push({ id: rowId, depth, label: member.title, selected: member.name === selected, current: member.name === selected ? "page" : undefined,
          icon: <ActionIcon name="user" size={15} />, metadata: member.candidate ? <span className="oc-tree-meta">候选</span> : undefined,
          restorationKey: rowId, dataAttributes: { "data-member-row": member.name } });
        visit(children.get(member.name) ?? [], depth + 1, new Set([...seen, member.name]));
      }
    };
    visit(roots, 1, new Set());
  }
  if (!rows.length) return <p className="oc-explorer__note">没有匹配的成员。</p>;
  return <AccessibleTree rows={rows} label="团队成员" onSelect={(id) => {
    if (id.startsWith("member:")) onOpen(id.slice("member:".length));
    else setClosed((current) => { const next = new Set(current); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  }} onToggle={(id, expanded) => setClosed((current) => { const next = new Set(current); if (expanded) next.delete(id); else next.add(id); return next; })} />;
}

// ---- object -----------------------------------------------------------------------

function Capability({ member }: { readonly member: TeamGraphMember }) {
  return <details className="oc-team-capability">
    <summary className="oc-object-row"><span className="oc-object-row__main"><strong>{member.name}</strong><small>{member.description || "没有写说明"}</small></span>
      <span className="oc-object-row__end">{member.kind === "skill" ? "做法" : member.kind === "tool" ? "工具" : "连接"}</span></summary>
    <div className="oc-object-row__body">
      {member.kind === "skill" ? member.instructions ? <ProcedureDocument value={member.instructions} />
        : <p>这里只公开了它的摘要。</p> : null}
      {member.kind === "tool" ? <><DisclosurePath kind="tool" /><ToolInputContract {...(member.inputSchema ? { schema: member.inputSchema } : {})} /></> : null}
    </div>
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
    <ol className="oc-object-list oc-team-history">{revisions.map((revision, index) => {
      const row = details.get(revision);
      return <li key={revision} className="oc-object-row" data-revision={revision}>
        <strong>第 {revisions.length - index} 版</strong>
        <span>{row?.reason || (index === revisions.length - 1 ? "最初的样子" : "改动")}</span>
        {revision === current ? <span className="oc-status" data-tone="ok">当前</span>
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
  return <article className="oc-object oc-team-object" aria-labelledby="team-member-title">
    <header className="oc-object__head">
      <div className="oc-object__title">
        <h1 id="team-member-title" tabIndex={-1} data-restoration-key="surface-title">{member.title}</h1>
        <span className="oc-status" data-tone={GROUP_TONE[member.group]}>{GROUP_LABEL[member.group]}</span>
        {member.title !== member.name ? <small>成员 {member.name}</small> : null}
      </div>
      <dl className="oc-object__facts oc-team-facts">
        <div><dt>职责</dt><dd>{member.description || "还没有写职责"}</dd></div>
        {node?.description && node.description !== member.description ? <div><dt>什么时候用</dt><dd>{node.description}</dd></div> : null}
        <div><dt>来源</dt><dd>{member.group === "builtin" ? "OC 内置" : member.group === "captured" ? "你添加的成员 / 内容" : "等你在右侧「等你决定」 里决定的草案"}</dd></div>
        {member.hand ? <div><dt>由谁来做</dt><dd>{member.hand}{member.division ? ` · ${member.division}` : ""}</dd></div> : null}
        {member.tools.length ? <div><dt>建议配套的外部工具</dt><dd>{member.tools.join("、")}<small>由你的 Agent 自己接入</small></dd></div> : null}
        {version ? <div><dt>版本</dt><dd>修订 {version.revision}</dd></div> : null}
      </dl>
    </header>
    <section className="oc-object__section oc-team-section" aria-labelledby="team-body-title">
      <h2 id="team-body-title">正文与能力</h2>
      {member.candidate ? <p className="oc-resource-muted">它还在培养中：草案「{member.candidate.title}」通过后成为正式成员。</p>
        : loading ? <p className="oc-resource-muted" aria-busy="true">正在读取正文…</p>
        : node?.instructions ? <ProcedureDocument value={node.instructions} /> : <p className="oc-resource-muted">这里只公开了它的摘要。</p>}
      {capabilities.length ? <div className="oc-object-list oc-team-capabilities">{capabilities.map((item) => <Capability key={item.id} member={item} />)}</div>
        : member.candidate || loading ? null : <p className="oc-resource-muted">还没有挂上能力。</p>}
    </section>
    {member.candidate ? null : <section className="oc-object__section oc-team-section" id="team-history" tabIndex={-1} aria-labelledby="team-history-title">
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
      onDone("已提交草案，在右侧「等你决定」里决定。");
    }, (reason: unknown) => { setError(failure(reason, "草案没有提交，请重试。")); setBusy(false); });
  }}>
    <p>改动不会马上生效：提交后成为一份草案，你在右侧「等你决定」里同意后才生效。</p>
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
  useReportView(selected && !selected.candidate ? `team://role/${selected.name}` : null);

  const live = useRef({ selected });
  live.current = { selected };
  useEffect(() => {
    const current = (context: DirectActionContext) => {
      const { selected: member } = live.current;
      if (!member || member.candidate) {
        context.notify(member?.candidate ? "培养中的成员先在右侧「等你决定」里决定草案，通过后才能编辑。" : "先在左侧选中一个成员。", true);
        return null;
      }
      return member;
    };
    const handlers: Record<string, DirectActionHandler> = {
      "team.share-draft": (context) => {
        const member = current(context);
        if (!member) return;
        context.open("生成团队成员分享草稿", (close) => <ShareDraftForm kind="team" sourceRef={`team/${member.name}`}
          title={member.title} onCancel={close} onSubmitting={() => { close(); context.navigate("/cockpit?v=user&user_view=sent"); }}
          onCreated={(draft) => { close(); context.navigate(shareDraftHref(draft.id)); }} />);
      },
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
  const group = ["candidate", "captured", "builtin"].includes(route.params.group ?? "") ? route.params.group! : "";
  const setQuery = (value: string) => {
    const params = new URLSearchParams({ v: "team" });
    if (group) params.set("group", group);
    if (name) params.set("obj", `role:${name}`);
    if (value) params.set("q", value);
    window.history.replaceState(null, "", `/cockpit?${params.toString()}`);
    window.dispatchEvent(new Event("cockpit-route-change"));
  };
  const counts = (["candidate", "captured", "builtin"] as const).map((key) => `${members.filter((member) => member.group === key).length} 个${GROUP_LABEL[key]}`);
  const open = (next: string) => {
    const params = new URLSearchParams({ v: "team", obj: `role:${next}` });
    if (group) params.set("group", group);
    onNavigate(`/cockpit?${params.toString()}`);
  };

  const loading = roster.isPending;
  const failed = roster.isError && !roster.data ? failure(roster.error, "团队目录暂时读不到。") : "";
  const collection = failed ? <div role="alert" className="oc-team-state"><h2>团队目录暂时读不到</h2><p>{failed}</p>
    <button type="button" onClick={() => { void roster.refetch(); }}>重新读取</button></div>
    : loading ? <div className="oc-collection"><Skeleton variant="cards" label="正在读取团队" rows={6} /></div>
    : !members.length ? <div className="oc-collection"><ResourceEmpty title="团队里还没有成员" /></div>
    : <MemberWall members={members} group={group} onOpen={open} />;

  const explorer: ExplorerSpec | undefined = name ? {
    back: { label: "全部团队", href: teamHref(group) }, label: "团队成员",
    search: { value: query, onChange: setQuery, placeholder: "查找成员…", label: "查找成员" },
    tree: loading ? <Skeleton rows={6} label="正在读取团队" /> : <MemberTree members={members} model={model} selected={name} query={query} onOpen={open} />,
  } : undefined;

  const object = !name ? null
    : selected ? <MemberObject member={selected} loading={!selected.candidate && tree.isPending} />
    : loading ? <Skeleton variant="page" label="正在读取成员" />
    : <div className="oc-team-state" role="alert"><p>找不到这个成员，它可能已被改名或移除。</p>
      <button type="button" onClick={() => onNavigate(teamHref(group))}>回到全部团队</button></div>;

  return <ResourcePage module="team" target={target} label="团队" onNavigate={onNavigate} primaryPending={loading}
    facts={selected ? memberFacts(selected) : undefined}
    heading={{ title: "团队", summary: loading ? "" : counts.join(" · ") }}
    view={name || !members.length ? undefined : <label className="oc-team-filter"><span>来源</span>
      <ComboBox label="来源" value={group} onChange={(value) => onNavigate(teamHref(value))}
        options={[{ value: "", label: "全部成员" }, ...(["candidate", "captured", "builtin"] as const).map((key) => ({ value: key, label: GROUP_LABEL[key] }))]} /></label>}
    bar={selected ? <span className="oc-region-bar__title"><b>成员</b><small>{GROUP_LABEL[selected.group]}</small></span> : undefined}
    collection={collection} explorer={explorer} object={object} />;
}
