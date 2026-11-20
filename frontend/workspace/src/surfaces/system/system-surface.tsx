import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { optimisticQueries } from "@/query/optimistic";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { SourceObservation, SystemPage } from "@oc/contract/experience";
import type { StorageHealthItem } from "@oc/contract/authority-read";
import type { ExternalToolState } from "@oc/contract/external-tools";
import { F5DenseOperations, F10SettingsAdmission } from "@/floorplans";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { probeQueries, queryKeys, systemApi, systemQueries, type AccountMember, type MembersPage, type ProjectRole, type TenantRole } from "@/query";
import "./system-surface.css";
import { InformationConnections } from "./information-connections";
import { InstanceAddressSurface } from "./instance-address";
import { InstanceUpdateSurface } from "./instance-update";
import { FilesSurface } from "./files-surface";
import { Dialog } from "@/ui/primitives";

function systemHref(kind: "connections" | "health", parameter?: { key: string; value: string }): string {
  const params = new URLSearchParams({ v: "onboarding" });
  if (kind !== "connections") params.set("system", kind);
  if (parameter?.value) params.set(parameter.key, parameter.value);
  return `/cockpit?${params.toString()}`;
}


function healthHref(view: "sources" | "storage", source?: string): string {
  const params = new URLSearchParams({ v: "onboarding", system: "health" });
  if (view !== "sources") params.set("health_view", view);
  if (source) params.set("source", source);
  return `/cockpit?${params.toString()}`;
}

function textError(error: unknown): string { return error instanceof Error ? error.message : "请求没有完成"; }
function time(value?: string | null): string { return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—"; }
function clientLabel(engine?: string | null): string { return engine === "cc" ? "Claude Code" : engine === "codex" ? "Codex" : "其他程序"; }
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
  const address = useQuery(systemQueries.address());
  const update = useQuery(systemQueries.update());
  const hasAddress = address.data?.managed === true;
  const hasServerUpdate = update.data?.managed === true;
  const view = route.params.connection_view === "external-tools" ? "external-tools" : route.params.connection_view === "members" ? "members"
    : route.params.connection_view === "address" && hasAddress ? "address"
    : route.params.connection_view === "update" && hasServerUpdate ? "update" : "programs";
  const navigation = <PageTabs label="接入与权限工作视角" current={view} onNavigate={onNavigate} items={[
    { id: "programs", label: "程序访问", href: systemHref("connections", { key: "connection_view", value: "programs" }) },
    { id: "external-tools", label: "外部工具", href: systemHref("connections", { key: "connection_view", value: "external-tools" }) },
    ...(canManageAccounts ? [{ id: "members", label: "成员与权限", href: systemHref("connections", { key: "connection_view", value: "members" }) }] : []),
    ...(hasAddress ? [{ id: "address", label: "访问地址", href: systemHref("connections", { key: "connection_view", value: "address" }) }] : []),
    ...(hasServerUpdate ? [{ id: "update", label: "版本更新", href: systemHref("connections", { key: "connection_view", value: "update" }) }] : []),
  ]} />;
  if (view === "address") return <InstanceAddressSurface navigation={navigation} canonicalHref={systemHref("connections", { key: "connection_view", value: "address" })} />;
  if (view === "update") return <InstanceUpdateSurface navigation={navigation} canonicalHref={systemHref("connections", { key: "connection_view", value: "update" })} />;
  if (view === "members") return canManageAccounts ? <MembersSurface navigation={navigation} /> : <section className="oc-m6-system-state" role="alert"><h1>无法管理成员与权限</h1><p>当前账号没有 account.manage 权限。</p></section>;
  if (view === "programs") return <ProgramAccessSurface navigation={navigation} />;
  if (view === "external-tools") return <ExternalToolsSurface navigation={navigation} />;
  return canManageAccounts ? <MembersSurface navigation={navigation} /> : <ProgramAccessSurface navigation={navigation} />;
}

const tenantRoleLabels: Record<TenantRole, string> = {
  owner: "所有者", admin: "管理员", member: "成员", auditor: "审计员",
};
const projectRoleLabels: Record<ProjectRole, string> = {
  owner: "项目所有者", editor: "编辑者", contributor: "贡献者", viewer: "只读",
};
type MemberPermissionChange = { member: AccountMember; permission: string; enabled: boolean };

function MembersSurface({ navigation }: { readonly navigation: ReactNode }) {
  const client = useQueryClient();
  const members = useQuery(systemQueries.members());
  const myAccess = useQuery(systemQueries.myAccess());
  const [invite, setInvite] = useState({ userId: "", email: "", displayName: "" });
  const [projectGrant, setProjectGrant] = useState<{ projectId: string; principalId: string; role: ProjectRole }>({ projectId: "", principalId: "", role: "viewer" });
  const [invited, setInvited] = useState<{ user: string; email: string } | null>(null);
  const [sessionTarget, setSessionTarget] = useState<AccountMember | null>(null);
  const [sessionRevoked, setSessionRevoked] = useState<string | null>(null);
  const refresh = async () => client.invalidateQueries({ queryKey: queryKeys.system.members() });
  const inviteMutation = useMutation({
    mutationFn: () => systemApi.inviteMember(invite.userId.trim(), invite.email.trim(), invite.displayName.trim()),
    onSuccess: async (result) => { setInvited({ user: result.user.id, email: result.email }); setInvite({ userId: "", email: "", displayName: "" }); await refresh(); },
  });
  const permissionMutation = useMutation({
    mutationFn: ({ member, permission, enabled }: MemberPermissionChange) => {
      const definition = members.data?.catalog.capabilities.find((item) => item.id === permission);
      const defaultEnabled = definition?.default_profiles.includes(member.permission_profile ?? "") === true;
      const next = { ...member.permission_overrides };
      if (enabled === defaultEnabled) delete next[permission]; else next[permission] = enabled;
      return systemApi.updateMemberPermissions(member, next);
    },
    optimistic: {
      scope: "system.members.permissions",
      confirm: (result, _variables, cache, keys) => {
        for (const key of keys) cache.setQueryData<MembersPage>(key, (current) => current ? {
          ...current, users: current.users.map((member) => member.id === result.user.id ? result.user : member),
        } : current);
      },
      updates: [optimisticQueries<MembersPage, MemberPermissionChange>(
        { queryKey: queryKeys.system.members() },
        (current, { member, permission, enabled }) => ({
        ...current,
        users: current.users.map((candidate) => candidate.id !== member.id ? candidate : {
          ...candidate,
          effective_permissions: enabled
            ? [...new Set([...candidate.effective_permissions, permission])]
            : candidate.effective_permissions.filter((item) => item !== permission),
        }),
        }),
      )],
    },
  });
  const roleMutation = useMutation({
    mutationFn: ({ member, role }: { member: AccountMember; role: TenantRole }) => systemApi.updateMemberRole(member, role),
    onSuccess: refresh,
  });
  const statusMutation = useMutation({ mutationFn: ({ id, status }: { id: string; status: "active" | "suspended" }) => systemApi.updateMemberStatus(id, status), onSuccess: refresh });
  const sessionMutation = useMutation({
    mutationFn: (member: AccountMember) => systemApi.revokeMemberSessions(member.id),
    onSuccess: async (_result, member) => {
      setSessionTarget(null);
      setSessionRevoked(member.display_name || member.id);
      await refresh();
    },
  });
  const projectMutation = useMutation({
    mutationFn: () => systemApi.updateProjectMembership(projectGrant.projectId, projectGrant.principalId, projectGrant.role),
    onSuccess: async () => { setProjectGrant((value) => ({ ...value, principalId: "", role: "viewer" })); await refresh(); },
  });
  const projectRemoval = useMutation({
    mutationFn: ({ member, projectId, revision }: { member: string; projectId: string; revision: number }) => systemApi.removeProjectMembership(projectId, member, revision),
    onSuccess: refresh,
  });
  if (members.isPending) return <>{navigation}<SurfaceState pending retry={() => void members.refetch()} /></>;
  if ((members.isError && members.data === undefined)) return <>{navigation}<SurfaceState pending={false} error={members.error} retry={() => void members.refetch()} /></>;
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
      <section className="oc-m6-member-invite"><header><h2>邀请成员</h2><p>指定成员邮箱后，对方使用 Google 或邮箱验证码登录；ContextOctopus 不保存密码。</p></header><form onSubmit={(event) => { event.preventDefault(); inviteMutation.mutate(); }}><label>账号 ID<input required pattern="[a-z0-9][a-z0-9-]{1,31}" value={invite.userId} onChange={(event) => setInvite({ ...invite, userId: event.target.value })} /></label><label>登录邮箱<input required type="email" value={invite.email} onChange={(event) => setInvite({ ...invite, email: event.target.value })} /></label><label>显示名称<input value={invite.displayName} onChange={(event) => setInvite({ ...invite, displayName: event.target.value })} /></label><button type="submit" disabled={inviteMutation.isPending}>{inviteMutation.isPending ? "正在邀请…" : "授权邮箱"}</button></form>
        {invited ? <div className="oc-m6-member-invite-code" role="status"><strong>{invited.user} 已等待登录</strong><p>{invited.email} 可在 7 天内从官网登录；首次成功登录会完成账号激活。</p><button type="button" onClick={() => setInvited(null)}>知道了</button></div> : null}
        {inviteMutation.isError ? <p role="alert">{textError(inviteMutation.error)}</p> : null}
      </section>
      {sessionTarget ? <Dialog open className="oc-m6-member-reset-preview" role="alertdialog" title="确认撤销成员会话"
        onOpenChange={(open) => { if (!open && !sessionMutation.isPending) setSessionTarget(null); }}>
        <div><strong>让 {sessionTarget.display_name || sessionTarget.id} 的所有会话立即失效？</strong><p>对方需要重新使用 Google 或邮箱验证码登录；成员身份和权限不会改变。</p></div>
        <span><button type="button" disabled={sessionMutation.isPending} onClick={() => setSessionTarget(null)}>取消</button><button type="button" disabled={sessionMutation.isPending} onClick={() => sessionMutation.mutate(sessionTarget)}>{sessionMutation.isPending ? "正在撤销…" : "确认撤销"}</button></span>
        {sessionMutation.isError ? <p role="alert">{textError(sessionMutation.error)}</p> : null}
      </Dialog> : null}
      {sessionRevoked ? <p role="status">{sessionRevoked} 的现有会话已撤销，需要重新登录。</p> : null}
      <section className="oc-m6-member-matrix" aria-label="成员能力矩阵"><header><div><h2>租户角色与产品能力</h2><p>账号管理由所有者和管理员角色派生；其余能力可独立收窄，变更按修订号即时生效。</p></div><button type="button" onClick={() => void members.refetch()}>刷新</button></header><div role="table" aria-label="成员与权限">
        <div role="row" className="oc-m6-member-head"><span role="columnheader">成员</span><span role="columnheader">状态</span><span role="columnheader">租户角色</span>{members.data.catalog.capabilities.map((permission) => <span role="columnheader" key={permission.id} title={permission.description}>{permission.label}</span>)}<span role="columnheader">账号操作</span></div>
        {members.data.users.map((member) => { const canChangeCapabilities = member.membership_status === "active" || member.membership_status === "pending"; return <div role="row" key={member.id}><span role="cell"><strong>{member.display_name || member.id}</strong><small>{member.id} · AuthN {member.account_role}</small></span><span role="cell">{member.status === "invited" ? "等待首次登录" : member.status === "active" ? "使用中" : "已停用"}</span><span role="cell">{member.tenant_role ? <select aria-label={`${member.display_name || member.id}：租户角色`} value={member.tenant_role} disabled={!canChangeTenantRoles || roleMutation.isPending || member.membership_status !== "active"} onChange={(event) => roleMutation.mutate({ member, role: event.target.value as TenantRole })}>{(Object.keys(tenantRoleLabels) as TenantRole[]).map((role) => <option key={role} value={role}>{tenantRoleLabels[role]}</option>)}</select> : <small>未配置</small>}</span>{members.data.catalog.capabilities.map((permission) => <span role="cell" key={permission.id}><input type="checkbox" aria-label={`${member.display_name || member.id}：${permission.label}`} checked={member.effective_permissions.includes(permission.id)} disabled={permissionMutation.isPending || !canChangeCapabilities} onChange={(event) => permissionMutation.mutate({ member, permission: permission.id, enabled: event.target.checked })} /></span>)}<span role="cell"><span className="oc-m6-member-actions">{member.account_role === "member" && member.status !== "invited" ? <button type="button" disabled={statusMutation.isPending} onClick={() => statusMutation.mutate({ id: member.id, status: member.status === "suspended" ? "active" : "suspended" })}>{member.status === "suspended" ? "恢复" : "停用"}</button> : null}{member.account_role === "member" ? <button type="button" aria-label={`撤销 ${member.display_name || member.id} 的所有会话`} disabled={sessionMutation.isPending} onClick={() => { setSessionRevoked(null); setSessionTarget(member); }}>撤销会话</button> : null}{member.account_role !== "member" ? "—" : null}</span></span></div>; })}
      </div>{permissionMutation.isError || roleMutation.isError || statusMutation.isError || sessionMutation.isError ? <p role="alert">{textError(permissionMutation.error ?? roleMutation.error ?? statusMutation.error ?? sessionMutation.error)}</p> : null}</section>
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
  const [revokeTarget, setRevokeTarget] = useState<string | null>(null);
  const issue = useMutation({
    mutationFn: () => systemApi.issueHand(label.trim(), engine),
    onSuccess: async (result) => { setMinted({ label: result.label, command: result.install_command }); setCopied(false); setLabel(""); await client.invalidateQueries({ queryKey: queryKeys.system.hands() }); },
  });
  const revoke = useMutation({
    mutationFn: (name: string) => systemApi.revokeHand(name),
    onSuccess: async () => { setRevokeTarget(null); await client.invalidateQueries({ queryKey: queryKeys.system.hands() }); },
  });
  if (hands.isPending) return <>{navigation}<SurfaceState pending retry={() => void hands.refetch()} /></>;
  if ((hands.isError && hands.data === undefined)) return <>{navigation}<SurfaceState pending={false} error={hands.error} retry={() => void hands.refetch()} /></>;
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
          {hands.data.hands.map((hand) => <div role="row" key={`${hand.label}:${hand.issued_at ?? ""}`}><span role="cell" data-label="名称"><strong>{hand.label}</strong><small>创建于 {time(hand.issued_at)}</small></span><span role="cell" data-label="客户端">{clientLabel(hand.engine)}</span><span role="cell" data-label="权限来源">继承 OC 账号</span><span role="cell" data-label="最近使用" data-never={!hand.last_seen || undefined}>{hand.last_seen ? time(hand.last_seen) : "从未使用"}</span><span role="cell" data-label="状态" data-revoked={hand.revoked || undefined}>{hand.revoked ? "已撤销" : "有效"}</span><span role="cell" data-label="操作">{hand.revoked ? "—" : <button type="button" disabled={revoke.isPending} onClick={() => setRevokeTarget(hand.label)}>撤销</button>}</span></div>)}
        </div>}
        {revoke.isError ? <p className="oc-m6-inline-error" role="alert">{textError(revoke.error)}</p> : null}<p className="oc-m6-ledger-note">撤销后最多 60 秒完全失效。账号权限不在这里重复配置。</p>
      </section>
      {revokeTarget ? <Dialog open title="确认撤销程序访问" role="alertdialog" onOpenChange={(open) => { if (!open && !revoke.isPending) setRevokeTarget(null); }}>
        <p>撤销「{revokeTarget}」的程序访问？</p>
        {revoke.isError ? <p role="alert">{textError(revoke.error)}</p> : null}
        <button type="button" disabled={revoke.isPending} onClick={() => setRevokeTarget(null)}>取消</button>
        <button type="button" disabled={revoke.isPending} onClick={() => revoke.mutate(revokeTarget)}>确认撤销</button>
      </Dialog> : null}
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
  if ((query.isError && query.data === undefined)) return <>{navigation}<SurfaceState pending={false} error={query.error} retry={() => void query.refetch()} /></>;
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

function HealthSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const status = useQuery(systemQueries.status());
  const view: "sources" | "storage" = route.params.health_view === "storage" ? "storage" : "sources";
  const navigation = <PageTabs label="健康工作视角" current={view} onNavigate={onNavigate} items={[{ id: "sources", label: "数据源", href: healthHref("sources") }, { id: "storage", label: "存储", href: healthHref("storage") }]} />;
  if (status.isPending) return <SurfaceState pending retry={() => void status.refetch()} />;
  if ((status.isError && status.data === undefined)) return <SurfaceState pending={false} error={status.error} retry={() => void status.refetch()} />;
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
    primary={<section className="oc-m6-health-index" id="health-title" tabIndex={-1}><header><h2>事实台账</h2><p>刷新只重新读取现有收据，不会运行 doctor。</p></header>{!rows.length ? <p className="oc-m6-empty">Authority 明确返回了空健康台账。</p> : rows.map((row) => <button key={row.name} type="button" data-state={row.state} aria-current={selectedName === row.name || undefined} onClick={() => onNavigate(healthHref(view, row.name))}><span>{stateLabels[row.state]}</span><strong>{row.name}</strong><small>{row.detail}</small></button>)}</section>}
    detail={<article className="oc-m6-health-detail"><h2>{selected?.name ?? `没有可展示的${view === "storage" ? "存储" : "数据源"}收据`}</h2>{selected ? <><p className="oc-m6-health-state" data-state={selected.state}>{stateLabels[selected.state]}</p><dl><div><dt>说明 / 指标</dt><dd>{selected.detail}</dd></div>{"at" in selected ? <div><dt>来源读取</dt><dd>{time(selected.at)}</dd></div> : null}{"target" in selected && selected.target ? <div><dt>Authority target</dt><dd><code>{selected.target}</code></dd></div> : null}</dl></> : <p>Authority 明确没有返回这个视角的健康收据。</p>}
        <div className="oc-m6-health-boundary"><strong>状态边界</strong><p>正常、不可达、空、未知分别呈现；未知不会被统计成健康。</p></div></article>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Storage receipt", value: page.storage?.generated_at ? time(page.storage.generated_at) : "unavailable" }, { label: "Freshness", value: page.storage?.stale ? `stale · ${page.storage.age_seconds ?? "?"}s` : "current receipt" }, { label: "Refresh", value: "read only · no doctor run" }]} />} />;
}

export function M6SystemSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "system.files") return <FilesSurface route={route} onNavigate={onNavigate} />;
  if (surfaceId === "system.integrations") return <InformationConnections route={route} onNavigate={onNavigate} />;
  if (surfaceId === "system.health") return <HealthSurface route={route} onNavigate={onNavigate} />;
  return <ConnectionsSurface route={route} onNavigate={onNavigate} />;
}
