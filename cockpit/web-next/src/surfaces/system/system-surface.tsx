import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { SourceObservation, SystemPage } from "@oc/contract/experience";
import type { StorageHealthItem } from "@oc/contract/authority-read";
import type { ExternalToolState } from "@oc/contract/external-tools";
import { F3IndexReader, F5DenseOperations, F10SettingsAdmission } from "@/floorplans";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { probeQueries, queryKeys, systemApi, systemQueries, type AccountMember, type DeskEntry, type MembersPage, type ProjectRole, type TenantRole } from "@/query";
import "./system-surface.css";
import { ConnectionDiagnostics, MachineConnections, MachineOnboarding } from "./machine-onboarding";
import { InformationConnections } from "../assistant/information-connections";
import { MemoryTabs, memoryHref } from "../knowledge/memory-navigation";

function systemHref(kind: "connections" | "health", parameter?: { key: string; value: string }): string {
  const params = new URLSearchParams({ v: "onboarding" });
  if (kind !== "connections") params.set("system", kind);
  if (parameter?.value) params.set(parameter.key, parameter.value);
  return `/?${params.toString()}`;
}

function filesHref(path?: string): string {
  return memoryHref("library", { desk_path: path });
}

function healthHref(view: "sources" | "storage" | "connections", source?: string): string {
  const params = new URLSearchParams({ v: "onboarding", system: "health" });
  if (view !== "sources") params.set("health_view", view);
  if (source) params.set("source", source);
  return `/?${params.toString()}`;
}

function textError(error: unknown): string { return error instanceof Error ? error.message : "请求没有完成"; }
function time(value?: string | null): string { return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—"; }
function clientLabel(engine?: string | null): string { return engine === "cc" ? "Claude Code" : engine === "codex" ? "Codex" : "其他程序"; }
function parentOf(path: string): string { return path.split("/").slice(0, -1).join("/"); }
function childOf(parent: string, name: string): string { return [parent, name].filter(Boolean).join("/"); }
function stateOf(source: SourceObservation): "healthy" | "empty" | "unavailable" | "failure" | "unknown" {
  if (source.ok) return source.state === "empty" ? "empty" : "healthy";
  if (source.state === "unavailable") return "unavailable";
  if (source.state === "error") return "failure";
  return "unknown";
}
function healthState(item: StorageHealthItem): "healthy" | "unavailable" | "failure" | "unknown" {
  if (!item.available) return "unavailable";
  if (item.ok === null) return "unknown";
  return item.ok ? "healthy" : "failure";
}
const stateLabels = { healthy: "正常", empty: "空", unavailable: "不可达", failure: "异常", unknown: "未知" } as const;

function SurfaceState({ pending, error, retry }: { readonly pending: boolean; readonly error?: unknown; readonly retry: () => void }) {
  return <section className="oc-m6-system-state" role={error ? "alert" : "status"}><span>{error ? "SOURCE FAILURE" : "READING AUTHORITY"}</span>
    <h1>{error ? "系统工作面没有到达" : "正在读取系统事实"}</h1><p>{error ? textError(error) : "不会用上次的结果填补当前未知。"}</p>
    {!pending && error ? <button type="button" onClick={retry}>重新读取</button> : null}</section>;
}

function ConnectionsSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const principal = useQuery(probeQueries.principal());
  const access = useQuery(systemQueries.myAccess());
  const canManageAccounts = access.data?.capabilities.includes("account.manage")
    ?? principal.data?.principal?.permissions?.includes("account.manage") === true;
  const view = route.params.connection_view === "add" ? "add" : route.params.connection_view === "programs" ? "programs" : route.params.connection_view === "external-tools" ? "external-tools" : route.params.connection_view === "members" ? "members" : "machines";
  const navigation = <PageTabs label="接入与权限工作视角" current={view} onNavigate={onNavigate} items={[
    { id: "machines", label: "机器与 Agent", href: systemHref("connections") },
    { id: "add", label: "接入新机器", href: systemHref("connections", { key: "connection_view", value: "add" }) },
    { id: "programs", label: "程序访问", href: systemHref("connections", { key: "connection_view", value: "programs" }) },
    { id: "external-tools", label: "外部工具", href: systemHref("connections", { key: "connection_view", value: "external-tools" }) },
    ...(canManageAccounts ? [{ id: "members", label: "成员与权限", href: systemHref("connections", { key: "connection_view", value: "members" }) }] : []),
  ]} />;
  if (view === "members") return canManageAccounts ? <MembersSurface navigation={navigation} /> : <section className="oc-m6-system-state" role="alert"><h1>无法管理成员与权限</h1><p>当前账号没有 account.manage 权限。</p></section>;
  if (view === "add") return <MachineOnboarding onNavigate={onNavigate} navigation={navigation} />;
  if (view === "programs") return <ProgramAccessSurface navigation={navigation} />;
  if (view === "external-tools") return <ExternalToolsSurface navigation={navigation} />;
  return <MachineConnections onNavigate={onNavigate} navigation={navigation} />;
}

const tenantRoleLabels: Record<TenantRole, string> = {
  owner: "所有者", admin: "管理员", member: "成员", auditor: "审计员",
};
const projectRoleLabels: Record<ProjectRole, string> = {
  owner: "项目所有者", editor: "编辑者", contributor: "贡献者", viewer: "只读",
};

function MembersSurface({ navigation }: { readonly navigation: ReactNode }) {
  const client = useQueryClient();
  const members = useQuery(systemQueries.members());
  const myAccess = useQuery(systemQueries.myAccess());
  const [invite, setInvite] = useState({ userId: "", displayName: "" });
  const [projectGrant, setProjectGrant] = useState<{ projectId: string; principalId: string; role: ProjectRole }>({ projectId: "", principalId: "", role: "viewer" });
  const [oneTime, setOneTime] = useState<{ user: string; code: string } | null>(null);
  const [oneTimeReset, setOneTimeReset] = useState<{ user: string; link: string } | null>(null);
  const [resetPreview, setResetPreview] = useState<string | null>(null);
  const refresh = async () => client.invalidateQueries({ queryKey: queryKeys.system.members() });
  const inviteMutation = useMutation({
    mutationFn: () => systemApi.inviteMember(invite.userId.trim(), invite.displayName.trim()),
    onSuccess: async (result) => { setOneTime({ user: result.user.id, code: result.code }); setInvite({ userId: "", displayName: "" }); await refresh(); },
  });
  const permissionMutation = useMutation({
    mutationFn: ({ member, permission, enabled }: { member: AccountMember; permission: string; enabled: boolean }) => {
      const definition = members.data?.catalog.capabilities.find((item) => item.id === permission);
      const defaultEnabled = definition?.default_profiles.includes(member.permission_profile ?? "") === true;
      const next = { ...member.permission_overrides };
      if (enabled === defaultEnabled) delete next[permission]; else next[permission] = enabled;
      return systemApi.updateMemberPermissions(member, next);
    },
    onMutate: ({ member, permission, enabled }) => {
      void client.cancelQueries({ queryKey: queryKeys.system.members() });
      const previous = client.getQueryData<MembersPage>(queryKeys.system.members());
      client.setQueryData<MembersPage>(queryKeys.system.members(), (current) => current ? {
        ...current,
        users: current.users.map((candidate) => candidate.id !== member.id ? candidate : {
          ...candidate,
          effective_permissions: enabled
            ? [...new Set([...candidate.effective_permissions, permission])]
            : candidate.effective_permissions.filter((item) => item !== permission),
        }),
      } : current);
      return { previous };
    },
    onError: (_error, _variables, context) => {
      if (context?.previous) client.setQueryData(queryKeys.system.members(), context.previous);
    },
    onSettled: refresh,
  });
  const roleMutation = useMutation({
    mutationFn: ({ member, role }: { member: AccountMember; role: TenantRole }) => systemApi.updateMemberRole(member, role),
    onSuccess: refresh,
  });
  const statusMutation = useMutation({ mutationFn: ({ id, status }: { id: string; status: "active" | "suspended" }) => systemApi.updateMemberStatus(id, status), onSuccess: refresh });
  const projectMutation = useMutation({
    mutationFn: () => systemApi.updateProjectMembership(projectGrant.projectId, projectGrant.principalId, projectGrant.role),
    onSuccess: async () => { setProjectGrant((value) => ({ ...value, principalId: "", role: "viewer" })); await refresh(); },
  });
  const projectRemoval = useMutation({
    mutationFn: ({ member, projectId, revision }: { member: string; projectId: string; revision: number }) => systemApi.removeProjectMembership(projectId, member, revision),
    onSuccess: refresh,
  });
  const resetMutation = useMutation({
    mutationFn: (id: string) => systemApi.issuePasswordReset(id),
    onSuccess: async (result) => {
      setOneTimeReset({ user: result.user.id, link: `${window.location.origin}/#reset=${result.code}` });
      setResetPreview(null);
      await refresh();
    },
  });
  if (members.isPending) return <>{navigation}<SurfaceState pending retry={() => void members.refetch()} /></>;
  if (members.isError) return <>{navigation}<SurfaceState pending={false} error={members.error} retry={() => void members.refetch()} /></>;
  const ownerProjects = (myAccess.data?.memberships ?? [])
    .filter((membership) => membership.scope_kind === "project" && membership.role === "owner")
    .map((membership) => membership.scope_ref.replace(/^project:\/\//, ""));
  const projectRows = members.data.users.flatMap((member) => member.project_memberships
    .filter((membership) => membership.status === "active")
    .map((membership) => ({ member, membership })));
  const canChangeTenantRoles = myAccess.data?.tenant_role === "owner";
  return <F10SettingsAdmission label="成员与权限" route={{ canonicalHref: systemHref("connections", { key: "connection_view", value: "members" }), restorationKey: "members-title" }}
    identity={<IdentityBand eyebrow="System · Authorization" title="成员与权限" meta={<span>{members.data.users.length} 个账号 · 租户 {members.data.tenant_id} · 权限目录 v{members.data.catalog.version}</span>} />}
    tertiaryNavigation={navigation}
    primary={<div className="oc-m6-members" id="members-title" tabIndex={-1}>
      <section className="oc-m6-member-invite"><header><h2>邀请成员</h2><p>邀请码只展示一次；激活前可预设产品能力，激活后可分配租户角色与项目访问。</p></header><form onSubmit={(event) => { event.preventDefault(); inviteMutation.mutate(); }}><label>账号 ID<input required pattern="[a-z0-9][a-z0-9-]{1,31}" value={invite.userId} onChange={(event) => setInvite({ ...invite, userId: event.target.value })} /></label><label>显示名称<input value={invite.displayName} onChange={(event) => setInvite({ ...invite, displayName: event.target.value })} /></label><button type="submit" disabled={inviteMutation.isPending}>{inviteMutation.isPending ? "正在邀请…" : "生成一次性邀请码"}</button></form>
        {oneTime ? <div className="oc-m6-member-invite-code" role="status"><strong>{oneTime.user} 的邀请码</strong><p>请通过独立安全渠道发送；关闭后无法再次读取。</p><code>{oneTime.code}</code><button type="button" onClick={() => setOneTime(null)}>我已保存并清除</button></div> : null}
        {inviteMutation.isError ? <p role="alert">{textError(inviteMutation.error)}</p> : null}
      </section>
      {resetPreview ? <section className="oc-m6-member-reset-preview" aria-label="密码重置签发预览"><div><strong>为 {resetPreview} 签发密码重置链接？</strong><p>新链接有效 30 分钟，并立即作废该账号此前未使用的重置链接；当前会话只会在用户成功设置新密码后失效。</p></div><span><button type="button" disabled={resetMutation.isPending} onClick={() => resetMutation.mutate(resetPreview)}>{resetMutation.isPending ? "正在签发…" : "确认签发"}</button><button type="button" onClick={() => setResetPreview(null)}>取消</button></span></section> : null}
      {oneTimeReset ? <section className="oc-m6-member-invite-code" role="status"><strong>{oneTimeReset.user} 的密码重置链接</strong><p>30 分钟内单次有效；请通过独立安全渠道发送。关闭后无法再次读取。</p><code>{oneTimeReset.link}</code><button type="button" onClick={() => setOneTimeReset(null)}>我已发送并清除</button></section> : null}
      <section className="oc-m6-member-matrix" aria-label="成员能力矩阵"><header><div><h2>租户角色与产品能力</h2><p>账号管理由所有者和管理员角色派生；其余能力可独立收窄，变更按修订号即时生效。</p></div><button type="button" onClick={() => void members.refetch()}>刷新</button></header><div role="table" aria-label="成员与权限">
        <div role="row" className="oc-m6-member-head"><span role="columnheader">成员</span><span role="columnheader">状态</span><span role="columnheader">租户角色</span>{members.data.catalog.capabilities.map((permission) => <span role="columnheader" key={permission.id} title={permission.description}>{permission.label}</span>)}<span role="columnheader">账号操作</span></div>
        {members.data.users.map((member) => { const requested = (members.data.password_reset_requests ?? []).find((item) => item.user_id === member.id); const canChangeCapabilities = member.membership_status === "active" || member.membership_status === "pending"; return <div role="row" key={member.id}><span role="cell"><strong>{member.display_name || member.id}</strong><small>{member.id} · AuthN {member.account_role}</small></span><span role="cell">{member.status === "invited" ? "待激活" : member.status === "active" ? requested ? <><strong>请求恢复</strong><small>{new Date(requested.requested_at).toLocaleString()}</small></> : "使用中" : "已停用"}</span><span role="cell">{member.tenant_role ? <select aria-label={`${member.display_name || member.id}：租户角色`} value={member.tenant_role} disabled={!canChangeTenantRoles || roleMutation.isPending || member.membership_status !== "active"} onChange={(event) => roleMutation.mutate({ member, role: event.target.value as TenantRole })}>{(Object.keys(tenantRoleLabels) as TenantRole[]).map((role) => <option key={role} value={role}>{tenantRoleLabels[role]}</option>)}</select> : <small>未配置</small>}</span>{members.data.catalog.capabilities.map((permission) => <span role="cell" key={permission.id}><input type="checkbox" aria-label={`${member.display_name || member.id}：${permission.label}`} checked={member.effective_permissions.includes(permission.id)} disabled={permissionMutation.isPending || !canChangeCapabilities} onChange={(event) => permissionMutation.mutate({ member, permission: permission.id, enabled: event.target.checked })} /></span>)}<span role="cell"><span className="oc-m6-member-actions">{member.status === "active" ? <button type="button" disabled={resetMutation.isPending} onClick={() => setResetPreview(member.id)}>{requested ? "签发重置" : "重置密码"}</button> : null}{member.account_role === "member" && member.status !== "invited" ? <button type="button" disabled={statusMutation.isPending} onClick={() => statusMutation.mutate({ id: member.id, status: member.status === "suspended" ? "active" : "suspended" })}>{member.status === "suspended" ? "恢复" : "停用"}</button> : null}{member.status === "invited" ? "—" : null}</span></span></div>; })}
      </div>{permissionMutation.isError || roleMutation.isError || statusMutation.isError || resetMutation.isError ? <p role="alert">{textError(permissionMutation.error ?? roleMutation.error ?? statusMutation.error ?? resetMutation.error)}</p> : null}</section>
      <section className="oc-m6-project-access" aria-label="项目访问"><header><div><h2>项目访问</h2><p>项目成员关系决定数据边界；租户角色不会自动获得项目访问。</p></div></header>
        {ownerProjects.length ? <form onSubmit={(event) => { event.preventDefault(); projectMutation.mutate(); }}><label>项目<select required value={projectGrant.projectId} onChange={(event) => setProjectGrant({ ...projectGrant, projectId: event.target.value })}><option value="">选择项目</option>{ownerProjects.map((project) => <option key={project} value={project}>{project}</option>)}</select></label><label>成员<select required value={projectGrant.principalId} onChange={(event) => setProjectGrant({ ...projectGrant, principalId: event.target.value })}><option value="">选择成员</option>{members.data.users.filter((member) => member.status === "active").map((member) => <option key={member.id} value={member.id}>{member.display_name || member.id}</option>)}</select></label><label>项目角色<select value={projectGrant.role} onChange={(event) => setProjectGrant({ ...projectGrant, role: event.target.value as ProjectRole })}>{(Object.keys(projectRoleLabels) as ProjectRole[]).map((role) => <option key={role} value={role}>{projectRoleLabels[role]}</option>)}</select></label><button type="submit" disabled={!projectGrant.projectId || !projectGrant.principalId || projectMutation.isPending}>授予访问</button></form> : <p className="oc-m6-project-access-note">当前账号不是任何项目的所有者，因此不能修改项目成员关系。</p>}
        <div className="oc-m6-project-access-list">{projectRows.length ? projectRows.map(({ member, membership }) => <article key={`${membership.project_id}:${member.id}`}><span><strong>{membership.project_id}</strong><small>{member.display_name || member.id} · {member.id}</small></span><b>{projectRoleLabels[membership.role]}</b>{ownerProjects.includes(membership.project_id) && membership.role !== "owner" ? <button type="button" disabled={projectRemoval.isPending} onClick={() => projectRemoval.mutate({ member: member.id, projectId: membership.project_id, revision: membership.revision })}>移除</button> : <span>—</span>}</article>) : <p>尚无项目成员关系。</p>}</div>
        {projectMutation.isError || projectRemoval.isError ? <p role="alert">{textError(projectMutation.error ?? projectRemoval.error)}</p> : null}
      </section>
    </div>}
    evidence={<EvidenceFooter items={[{ label: "Identity", value: "Account ObjectDB" }, { label: "Authorization", value: "Authorization ObjectDB" }, { label: "Enforcement", value: "default deny · revision CAS" }]} />} />;
}

function ProgramAccessSurface({ navigation }: { navigation: ReactNode }) {
  const client = useQueryClient();
  const hands = useQuery(systemQueries.hands());
  const [label, setLabel] = useState("");
  const [engine, setEngine] = useState("cc");
  const [creating, setCreating] = useState(false);
  const [minted, setMinted] = useState<{ label: string; command: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const issue = useMutation({
    mutationFn: () => systemApi.issueHand(label.trim(), engine),
    onSuccess: async (result) => { setMinted({ label: result.label, command: result.install_command }); setCopied(false); setLabel(""); await client.invalidateQueries({ queryKey: queryKeys.system.hands() }); },
  });
  const revoke = useMutation({
    mutationFn: (name: string) => systemApi.revokeHand(name),
    onSuccess: async () => client.invalidateQueries({ queryKey: queryKeys.system.hands() }),
  });
  if (hands.isPending) return <>{navigation}<SurfaceState pending retry={() => void hands.refetch()} /></>;
  if (hands.isError) return <>{navigation}<SurfaceState pending={false} error={hands.error} retry={() => void hands.refetch()} /></>;
  const live = hands.data.hands.filter((hand) => !hand.revoked);
  const submit = (event: FormEvent) => { event.preventDefault(); if (label.trim()) issue.mutate(); };
  return <F10SettingsAdmission label="程序访问" route={{ canonicalHref: systemHref("connections", { key: "connection_view", value: "programs" }), restorationKey: "program-access-title" }}
    identity={<IdentityBand eyebrow="System · Connections" title="程序访问" meta={<span>{live.length} 个有效凭据 · 仅用于外部程序调用 OC</span>} />}
    tertiaryNavigation={navigation}
    primary={<div className="oc-m6-program-access" id="program-access-title" tabIndex={-1}>
      <header><div><h2>外部程序凭据</h2><p>普通开发机接入不需要手动创建。只有 MCP 客户端、机器人或其他程序调用 OC 时才使用。</p></div><button type="button" onClick={() => setCreating((value) => !value)}>{creating ? "取消添加" : "添加程序访问"}</button></header>
      {creating ? <section className="oc-m6-admission"><form onSubmit={submit}><label>连接名称<input value={label} onChange={(event) => setLabel(event.target.value)} pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,47}" placeholder="my-codex" required /></label>
        <label>客户端<select value={engine} onChange={(event) => setEngine(event.target.value)}><option value="cc">Claude Code</option><option value="codex">Codex</option><option value="other">其他程序</option></select></label>
        <button type="submit" disabled={!label.trim() || issue.isPending}>{issue.isPending ? "正在创建…" : "创建一次性配置"}</button></form>
        {issue.isError ? <p className="oc-m6-inline-error" role="alert">{textError(issue.error)}</p> : null}
        {minted ? <div className="oc-m6-one-time" role="alert"><strong>{minted.label} 的一次性配置</strong><p>只显示这一次。复制后在目标程序所在的机器执行。</p><code>{minted.command}</code><div><button type="button" onClick={() => { void getPlatformBridge().copyText(minted.command).then(() => setCopied(true)); }}>{copied ? "已复制" : "复制配置"}</button><button type="button" onClick={() => { setMinted(null); setCreating(false); }}>完成并清除</button></div></div> : null}
      </section> : null}
      <section className="oc-m6-hand-ledger">
        {!hands.data.hands.length ? <div className="oc-m6-empty"><h2>没有程序凭据</h2><p>这不会影响已经接入的机器或 Agent。</p></div> : <div className="oc-m6-ledger-table" role="table" aria-label="程序访问凭据">
          <div role="row" className="oc-m6-ledger-head"><span role="columnheader">名称</span><span role="columnheader">客户端</span><span role="columnheader">权限来源</span><span role="columnheader">最近使用</span><span role="columnheader">状态</span><span role="columnheader">操作</span></div>
          {hands.data.hands.map((hand) => <div role="row" key={`${hand.label}:${hand.issued_at ?? ""}`}><span role="cell" data-label="名称"><strong>{hand.label}</strong><small>创建于 {time(hand.issued_at)}</small></span><span role="cell" data-label="客户端">{clientLabel(hand.engine)}</span><span role="cell" data-label="权限来源">继承 OC 账号</span><span role="cell" data-label="最近使用" data-never={!hand.last_seen || undefined}>{hand.last_seen ? time(hand.last_seen) : "从未使用"}</span><span role="cell" data-label="状态" data-revoked={hand.revoked || undefined}>{hand.revoked ? "已撤销" : "有效"}</span><span role="cell" data-label="操作">{hand.revoked ? "—" : <button type="button" disabled={revoke.isPending} onClick={() => { if (window.confirm(`撤销「${hand.label}」的程序访问？`)) revoke.mutate(hand.label); }}>撤销</button>}</span></div>)}
        </div>}
        {revoke.isError ? <p className="oc-m6-inline-error" role="alert">{textError(revoke.error)}</p> : null}<p className="oc-m6-ledger-note">撤销后最多 60 秒完全失效。账号权限不在这里重复配置。</p>
      </section>
    </div>}
    evidence={<EvidenceFooter items={[{ label: "归属", value: "当前 OC 账号" }, { label: "权限", value: "继承账号" }, { label: "撤销", value: "≤ 60 秒" }]} />} />;
}

const externalStateLabel: Record<ExternalToolState, string> = {
  declared: "已声明", warming: "连接中", ready: "可用", degraded: "降级",
  unavailable: "不可达", "contract-drift": "合同漂移",
};

function ExternalToolsSurface({ navigation }: { readonly navigation: ReactNode }) {
  const query = useQuery(systemQueries.externalTools());
  if (query.isPending) return <>{navigation}<SurfaceState pending retry={() => void query.refetch()} /></>;
  if (query.isError) return <>{navigation}<SurfaceState pending={false} error={query.error} retry={() => void query.refetch()} /></>;
  const page = query.data;
  const ready = page.external_tools.filter((item) => item.state === "ready").length;
  return <F10SettingsAdmission label="外部工具" route={{ canonicalHref: systemHref("connections", { key: "connection_view", value: "external-tools" }), restorationKey: "external-tools-title" }}
    identity={<IdentityBand eyebrow="System · Connections" title="外部工具" meta={<span>{ready}/{page.count} 个 binding 可用 · 经 agentgateway 集中管理</span>} actions={<button type="button" disabled={query.isFetching} onClick={() => void query.refetch()}>{query.isFetching ? "正在探测…" : "重新读取"}</button>} />}
    tertiaryNavigation={navigation}
    primary={<section className="oc-m6-external-tools" id="external-tools-title" tabIndex={-1}>
      <header><div><h2>外部能力台账</h2><p>Role 与合同是声明事实；状态来自 OC 运行时，不会把不可达伪装成未声明。</p></div></header>
      {!page.external_tools.length ? <div className="oc-m6-empty"><h2>没有声明外部工具</h2><p>Team 当前没有 McpBinding。</p></div> : <div className="oc-m6-external-table" role="table" aria-label="外部工具状态">
        <div role="row" className="oc-m6-external-head"><span role="columnheader">Binding</span><span role="columnheader">Role</span><span role="columnheader">工具</span><span role="columnheader">状态</span><span role="columnheader">最近成功</span></div>
        {page.external_tools.map((item) => <article role="row" key={item.binding_id} data-state={item.state}>
          <span role="cell" data-label="Binding"><strong>{item.binding_id}</strong><code>{item.route}</code></span>
          <span role="cell" data-label="Role"><code>{item.role_ref}</code></span>
          <span role="cell" data-label="工具">{item.observed_tool_count ?? "—"} / {item.declared_tool_count}</span>
          <span role="cell" data-label="状态"><b>{externalStateLabel[item.state]}</b>{item.error ? <small>{item.error}</small> : null}</span>
          <span role="cell" data-label="最近成功">{time(item.last_success)}</span>
        </article>)}
      </div>}
    </section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team McpBinding + runtime registry" }, { label: "Gateway", value: "deployed-unit://core/agentgateway" }, { label: "Refresh", value: "read only" }]} />} />;
}

type SortKey = "name" | "size" | "mtime";
interface TrashReceipt { readonly trashId: string; readonly path: string; }

function FilesIdentity({ meta }: { readonly meta: string }) {
  return <IdentityBand eyebrow="知识 · 记忆 · 资料库" title="资料库" meta={<span>{meta}</span>} />;
}

function decodeDeskFile(file: { readonly content?: string; readonly encoding?: "utf-8" | "base64" } | undefined): string {
  if (!file) return "";
  return file.encoding === "base64" ? `[binary base64]\n${file.content ?? ""}` : file.content ?? "";
}

export function MemoryLibrarySurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const desk = useQuery(systemQueries.desk());
  const target = route.params.desk_path ?? "";
  const stat = useQuery({ ...systemQueries.deskStat(target), enabled: Boolean(target) });
  const targetEntry = stat.data?.entry;
  const directory = !target ? "" : targetEntry?.kind === "directory" ? target : parentOf(target);
  const listing = useQuery({ ...systemQueries.deskList(directory), enabled: !target || Boolean(targetEntry) });
  const body = useQuery({ ...systemQueries.deskRead(target), enabled: targetEntry?.kind === "file" });
  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState<"name" | "semantic">("name");
  const [submitted, setSubmitted] = useState({ query: "", path: "" });
  const search = useQuery(systemQueries.deskSearch(submitted.path, submitted.query));
  const [sort, setSort] = useState<SortKey>("name");
  const [newDir, setNewDir] = useState("");
  const [showNewDir, setShowNewDir] = useState(false);
  const [moveTarget, setMoveTarget] = useState("");
  const [trash, setTrash] = useState<TrashReceipt[]>([]);
  const [operationError, setOperationError] = useState("");
  const navigatePath = (path: string) => onNavigate(filesHref(path));
  const refresh = async () => {
    await Promise.all([client.invalidateQueries({ queryKey: queryKeys.system.desk() }), client.invalidateQueries({ queryKey: queryKeys.system.all })]);
  };
  const operation = useMutation({ mutationFn: (run: () => Promise<Record<string, unknown>>) => run(), onSuccess: refresh, onError: (error) => setOperationError(textError(error)) });
  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return [...(listing.data?.entries ?? [])].filter((entry) => !needle || String(entry.name ?? "").toLowerCase().includes(needle)).sort((a, b) => {
      const dirs = Number(b.kind === "directory") - Number(a.kind === "directory");
      if (dirs) return dirs;
      if (sort === "size") return (b.size ?? 0) - (a.size ?? 0);
      if (sort === "mtime") return (b.mtime_ns ?? 0) - (a.mtime_ns ?? 0);
      return String(a.name ?? "").localeCompare(String(b.name ?? ""));
    });
  }, [listing.data?.entries, query, sort]);
  if (desk.isPending) return <F3IndexReader label="记忆资料库" state="loading" route={{ canonicalHref: filesHref(), restorationKey: "files-title" }} identity={<FilesIdentity meta="正在读取个人资料库" />} tertiaryNavigation={<MemoryTabs active="library" onNavigate={onNavigate} />} />;
  if (desk.isError) return <F3IndexReader label="记忆资料库" state="error" route={{ canonicalHref: filesHref(), restorationKey: "files-title" }} identity={<FilesIdentity meta="个人资料库暂不可达" />} tertiaryNavigation={<MemoryTabs active="library" onNavigate={onNavigate} />} onRetry={() => void desk.refetch()} />;
  if (desk.data.desk === null) return <F3IndexReader label="记忆资料库" state="unavailable" route={{ canonicalHref: filesHref(), restorationKey: "files-title" }} identity={<FilesIdentity meta="当前身份没有可用的资料库" />} tertiaryNavigation={<MemoryTabs active="library" onNavigate={onNavigate} />} onRetry={() => void desk.refetch()} />;
  const resolving = Boolean(target) && stat.isPending;
  const missing = Boolean(target) && !stat.isPending && !stat.isError && (!stat.data?.ok || !targetEntry);
  const failure = stat.error ?? listing.error ?? body.error;
  const crumbs = directory ? directory.split("/").map((name, index, all) => ({ name, path: all.slice(0, index + 1).join("/") })) : [];
  const selectedPath = targetEntry?.kind === "file" ? target : "";
  const upload = async (file: File) => {
    const encoded = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onerror = () => reject(reader.error); reader.onload = () => { const value = String(reader.result ?? ""); resolve(value.slice(value.indexOf(",") + 1)); }; reader.readAsDataURL(file); });
    operation.mutate(() => systemApi.writeDesk(childOf(directory, file.name), encoded, "base64"));
  };
  const remove = (entry: DeskEntry) => {
    const path = childOf(directory, String(entry.name ?? ""));
    operation.mutate(async () => {
      // Directory listings are deliberately shallow and do not hash every
      // entry. Resolve the strong CAS etag only when the user chooses the
      // destructive action, otherwise every list would read every body/tree.
      const current = entry.etag ? entry : (await systemApi.statDesk(path)).entry;
      if (!current?.etag) throw new Error("无法取得对象的当前版本，请刷新后重试。");
      const result = await systemApi.trashDesk(path, current.etag);
      const trashId = typeof result.trash_id === "string" ? result.trash_id : "";
      if (trashId) setTrash((prior) => [{ trashId, path }, ...prior].slice(0, 10));
      if (target === path) navigatePath(directory);
      return result;
    });
  };
  return <F3IndexReader label="记忆资料库" route={{ canonicalHref: filesHref(), detailParam: "desk_path", selectionActive: Boolean(selectedPath), restorationKey: "files-title" }}
    identity={<FilesIdentity meta={`${listing.data?.entries?.length ?? 0} 个当前目录条目 · ${desk.data.desk.root_ref}`} />}
    tertiaryNavigation={<MemoryTabs active="library" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m6-file-toolbar"><nav aria-label="资料库路径"><button type="button" onClick={() => navigatePath("")}>资料库</button>{crumbs.map((crumb) => <span key={crumb.path}>/ <button type="button" onClick={() => navigatePath(crumb.path)}>{crumb.name}</button></span>)}</nav>
      <div><button type="button" onClick={() => void refresh()}>刷新</button><button type="button" onClick={() => setShowNewDir(true)}>新建目录</button><label>上传<input type="file" onChange={(event) => { const file = event.target.files?.[0]; if (file) void upload(file); }} /></label></div></div>}
    secondary={<section className="oc-m6-file-index"><header><label><span>{searchMode === "name" ? "在本目录查找" : "检索当前目录及子目录正文"}</span><input type="search" maxLength={2000} value={query} onChange={(event) => setQuery(event.target.value)} placeholder={searchMode === "name" ? "文件名" : "描述要查找的内容"} /></label><label><span>排序</span><select value={sort} onChange={(event) => setSort(event.target.value as SortKey)}><option value="name">名称</option><option value="mtime">时间</option><option value="size">大小</option></select></label></header>
      <div className="oc-m6-file-search-mode" role="group" aria-label="文件查找模式"><button type="button" aria-pressed={searchMode === "name"} onClick={() => setSearchMode("name")}>名称</button><button type="button" aria-pressed={searchMode === "semantic"} onClick={() => setSearchMode("semantic")}>语义</button>{searchMode === "semantic" ? <button type="button" disabled={!query.trim() || search.isFetching} onClick={() => { const next = { query: query.trim(), path: directory }; if (next.query === submitted.query && next.path === submitted.path) void search.refetch(); else setSubmitted(next); }}>搜索</button> : null}</div>
      {searchMode === "semantic" ? <div aria-live="polite">{search.isError ? <p role="alert">{textError(search.error)}</p> : search.isFetching ? <p>正在检索…</p> : !submitted.query ? <p>输入内容后点击搜索；不会自动调用模型。</p> : <><p>检索范围：{submitted.path || "Desk"} · {search.data?.count ?? 0} 个正文命中</p>{search.data?.hits.map((hit) => <button key={hit.ref} type="button" onClick={() => navigatePath(hit.path!)}><strong>{hit.name}</strong><small>{hit.ref} · {hit.score.toFixed(3)}</small><p>{hit.snippet}</p></button>)}</>}</div> : null}
      <div hidden={searchMode === "semantic"}>
        {showNewDir ? <form onSubmit={(event) => { event.preventDefault(); if (!newDir.trim()) return; operation.mutate(() => systemApi.mkdirDesk(childOf(directory, newDir.trim()))); setNewDir(""); setShowNewDir(false); }}><input autoFocus value={newDir} onChange={(event) => setNewDir(event.target.value)} placeholder="新目录名" aria-label="新目录名" /><button type="submit">创建</button><button type="button" onClick={() => setShowNewDir(false)}>取消</button></form> : null}
        {missing ? <p className="oc-m6-inline-error" role="alert">这个 Desk 对象不存在，或当前身份不可见。 <button type="button" onClick={() => navigatePath("")}>返回根目录</button></p> : resolving || listing.isPending ? <p className="oc-m6-empty">正在读取目录…</p> : failure ? <p className="oc-m6-inline-error" role="alert">{textError(failure)} <button type="button" onClick={() => navigatePath("")}>返回根目录</button></p> : !rows.length ? <p className="oc-m6-empty">{query ? "本目录没有匹配条目。" : "这个目录是空的。"}</p> : rows.map((entry) => { const path = childOf(directory, String(entry.name ?? "")); return <div className="oc-m6-file-row" key={entry.ref ?? path} data-active={path === selectedPath || undefined}><button type="button" onClick={() => navigatePath(path)}><span aria-hidden>{entry.kind === "directory" ? "目录" : "文件"}</span><strong>{entry.name}</strong><small>{entry.kind === "directory" ? "目录" : `${entry.size ?? 0} B`}</small></button><button type="button" disabled={operation.isPending} onClick={() => remove(entry)} aria-label={`回收 ${entry.name ?? "条目"}`}>回收</button></div>; })}
        </div>
      </section>}
    primary={<article className="oc-m6-file-reader" id="files-title" tabIndex={-1}><header><button type="button" onClick={() => navigatePath(directory)}>← 返回目录</button><span>按需读取正文</span><h2>{targetEntry?.name ?? "文件预览"}</h2><code>{selectedPath || desk.data.desk.root_ref}</code></header>
        {operationError ? <p className="oc-m6-inline-error" role="alert">{operationError}</p> : null}{trash.length ? <aside><strong>本次会话可撤销</strong>{trash.map((receipt) => <div key={receipt.trashId}><code>{receipt.path}</code><button type="button" onClick={() => operation.mutate(async () => { const result = await systemApi.restoreDesk(receipt.trashId); setTrash((prior) => prior.filter((item) => item.trashId !== receipt.trashId)); return result; })}>恢复</button></div>)}</aside> : null}
        {selectedPath ? <><pre>{body.isPending ? "正在读取正文…" : body.isError ? textError(body.error) : decodeDeskFile(body.data?.file)}</pre><form onSubmit={(event) => { event.preventDefault(); if (targetEntry?.etag && moveTarget) { operation.mutate(async () => { const result = await systemApi.moveDesk(selectedPath, moveTarget, targetEntry.etag!); navigatePath(moveTarget); return result; }); } }}><label>移动 / 归档到<input value={moveTarget} onChange={(event) => setMoveTarget(event.target.value)} placeholder="Desk 相对路径" /></label><button type="submit" disabled={!moveTarget || !targetEntry?.etag}>移动</button></form></> : <p>选择文件按需读取；打开目录只列一层，不递归扫描正文。</p>}
      </article>}
    evidence={<EvidenceFooter observedAt={desk.data.observed_at} items={[{ label: "Root", value: desk.data.desk.root_ref }, { label: "Scope", value: "principal, not project" }, { label: "Trash", value: "session receipts only" }]} />} />;
}

function HealthSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const status = useQuery(systemQueries.status());
  const view: "sources" | "storage" | "connections" = route.params.health_view === "storage" ? "storage" : route.params.health_view === "connections" ? "connections" : "sources";
  const navigation = <PageTabs label="健康工作视角" current={view} onNavigate={onNavigate} items={[{ id: "sources", label: "数据源", href: healthHref("sources") }, { id: "storage", label: "存储", href: healthHref("storage") }, { id: "connections", label: "连接诊断", href: healthHref("connections") }]} />;
  if (view === "connections") return <ConnectionDiagnostics navigation={navigation} {...(route.params.source ? { selectedRef: route.params.source } : {})} onNavigate={onNavigate} />;
  if (status.isPending) return <SurfaceState pending retry={() => void status.refetch()} />;
  if (status.isError) return <SurfaceState pending={false} error={status.error} retry={() => void status.refetch()} />;
  const page: SystemPage = status.data;
  const sourceRows = Object.entries(page.sources).map(([name, source]) => ({ name, state: stateOf(source), detail: source.detail ?? "Authority source", at: source.fetched_at }));
  const storageRows = Object.entries(page.storage?.items ?? {}).map(([name, item]) => ({ name, state: healthState(item), detail: Object.entries(item.metrics).map(([key, value]) => `${key}=${String(value)}`).join(" · ") || "没有指标", target: item.target_ref }));
  const rows = view === "storage" ? storageRows : sourceRows;
  const selectedName = route.params.source ?? "";
  const selected = rows.find((row) => row.name === selectedName);
  const bad = rows.filter((row) => row.state === "failure" || row.state === "unavailable").length;
  const floorState = rows.some((row) => row.state !== "healthy" && row.state !== "empty") ? "partial" : "normal";
  return <F5DenseOperations label="系统健康" state={floorState} route={{ canonicalHref: healthHref(view), detailParam: "source", selectionActive: Boolean(route.params.source), restorationKey: "health-title" }}
    identity={<IdentityBand eyebrow={`System · Receipt / ${view}`} title={view === "storage" ? "存储健康" : "数据源健康"} meta={<span>{rows.length} 项观测 · {bad} 项需要注意</span>} actions={<button type="button" onClick={() => void status.refetch()}>重新读取收据</button>} />}
    tertiaryNavigation={navigation}
    primary={<section className="oc-m6-health-index" id="health-title" tabIndex={-1}><header><span>CAPABILITY READINESS</span><h2>事实台账</h2><p>刷新只重新读取现有收据，不会运行 doctor。</p></header>{!rows.length ? <p className="oc-m6-empty">Authority 明确返回了空健康台账。</p> : rows.map((row) => <button key={row.name} type="button" data-state={row.state} aria-current={selectedName === row.name || undefined} onClick={() => onNavigate(healthHref(view, row.name))}><span>{stateLabels[row.state]}</span><strong>{row.name}</strong><small>{row.detail}</small></button>)}</section>}
    detail={<article className="oc-m6-health-detail"><span>SELECTED RECEIPT</span><h2>{selected?.name ?? `没有可展示的${view === "storage" ? "存储" : "数据源"}收据`}</h2>{selected ? <><p className="oc-m6-health-state" data-state={selected.state}>{stateLabels[selected.state]}</p><dl><div><dt>说明 / 指标</dt><dd>{selected.detail}</dd></div>{"at" in selected ? <div><dt>来源读取</dt><dd>{time(selected.at)}</dd></div> : null}{"target" in selected && selected.target ? <div><dt>Authority target</dt><dd><code>{selected.target}</code></dd></div> : null}</dl></> : <p>Authority 明确没有返回这个视角的健康收据。</p>}
        <div className="oc-m6-health-boundary"><strong>状态边界</strong><p>正常、不可达、空、未知分别呈现；未知不会被统计成健康。</p></div></article>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Storage receipt", value: page.storage?.generated_at ? time(page.storage.generated_at) : "unavailable" }, { label: "Freshness", value: page.storage?.stale ? `stale · ${page.storage.age_seconds ?? "?"}s` : "current receipt" }, { label: "Refresh", value: "read only · no doctor run" }]} />} />;
}

export function M6SystemSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "system.integrations") return <InformationConnections route={route} onNavigate={onNavigate} />;
  if (surfaceId === "system.health") return <HealthSurface route={route} onNavigate={onNavigate} />;
  return <ConnectionsSurface route={route} onNavigate={onNavigate} />;
}
