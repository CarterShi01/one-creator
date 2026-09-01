import { useCallback, useEffect, useState } from "react";
import { Check, Copy, Laptop, LogOut, RefreshCw, ShieldOff, UserPlus, X } from "lucide-react";
import {
  ApiError,
  fetchMemberCredentials,
  fetchMembers,
  fetchMyPermissions,
  inviteMember,
  revokeMemberCredential,
  revokeMemberSessions,
  updateMemberPermissions,
  updateMemberStatus,
  type AccountMember,
  type MemberCredential,
  type MembersPage,
  type PermissionDefinition,
} from "../api";
import { Button, ErrorState, LoadingState, SectionHeader } from "../ui";

const STATUS_LABEL: Record<AccountMember["status"], string> = {
  invited: "待激活",
  active: "使用中",
  suspended: "已停用",
};

export function MyPermissionDomain() {
  const [value, setValue] = useState<Awaited<ReturnType<typeof fetchMyPermissions>> | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    void fetchMyPermissions().then(setValue).catch((reason) => setError(messageOf(reason)));
  }, []);
  if (error) return <ErrorState headingLevel={2} title="暂时无法读取我的能力" description={error} />;
  if (!value) return <LoadingState label="正在读取我的能力…" headingLevel={2} />;
  return (
    <div className="grid gap-4">
      <SectionHeader eyebrow={`Permission revision ${value.permission_revision}`} title="我的能力"
        description="这里展示当前账号实际生效的产品能力。数据访问在当前三人阶段统一共享。" />
      <ul className="m-0 grid list-none gap-2 p-0 sm:grid-cols-2">
        {value.catalog.permissions.map((permission) => {
          const enabled = value.effective_permissions.includes(permission.id);
          return (
            <li key={permission.id} className="oc-surface grid grid-cols-[auto_minmax(0,1fr)] gap-3 p-3">
              <span className="mt-0.5 grid h-5 w-5 place-items-center rounded-full" style={{
                color: enabled ? "var(--ok)" : "var(--muted)",
                background: enabled ? "var(--accent-ghost)" : "var(--panel2)",
              }}>{enabled ? <Check size={13} aria-hidden /> : "—"}</span>
              <div><div className="text-sm font-medium">{permission.label}</div>
                <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>{permission.description}</p></div>
            </li>
          );
        })}
      </ul>
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>需要调整时，请联系 Founder 在“成员与权限”中修改；变更无需重新登录。</p>
    </div>
  );
}

export function MembersPermissionDomain() {
  const [page, setPage] = useState<MembersPage | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [invite, setInvite] = useState({ user_id: "", display_name: "" });
  const [inviteCode, setInviteCode] = useState<{ user: string; code: string } | null>(null);
  const [devices, setDevices] = useState<{ member: AccountMember; rows: MemberCredential[] } | null>(null);
  const [deviceError, setDeviceError] = useState("");

  const reload = useCallback(async () => {
    setError("");
    try {
      setPage(await fetchMembers());
    } catch (reason) {
      setError(messageOf(reason));
    }
  }, []);

  useEffect(() => { void reload(); }, [reload]);

  const perform = async (key: string, operation: () => Promise<unknown>) => {
    setBusy(key);
    setError("");
    try {
      await operation();
      await reload();
    } catch (reason) {
      setError(messageOf(reason));
      if (reason instanceof ApiError && reason.status === 409) await reload();
    } finally {
      setBusy("");
    }
  };

  const openDevices = async (member: AccountMember) => {
    setBusy(`${member.id}:devices`);
    setDeviceError("");
    try {
      const result = await fetchMemberCredentials(member.id);
      setDevices({ member, rows: result.credentials });
    } catch (reason) {
      setDeviceError(messageOf(reason));
    } finally {
      setBusy("");
    }
  };

  const revokeDevice = async (credential: MemberCredential) => {
    if (!devices) return;
    const member = devices.member;
    setBusy(`${member.id}:credential:${credential.kind}:${credential.label}`);
    setDeviceError("");
    try {
      await revokeMemberCredential(member.id, credential);
      const result = await fetchMemberCredentials(member.id);
      setDevices({ member, rows: result.credentials });
    } catch (reason) {
      setDeviceError(messageOf(reason));
    } finally {
      setBusy("");
    }
  };

  if (!page && !error) return <LoadingState label="正在读取成员与权限…" headingLevel={2} />;
  if (!page) return <ErrorState headingLevel={2} title="成员信息暂时不可用" description={error} action={<Button onPress={() => void reload()}>重试</Button>} />;

  const permissions = page.catalog.permissions;
  const activationUrl = inviteCode
    ? `${window.location.origin}/#invite=${encodeURIComponent(inviteCode.code)}`
    : "";
  return (
    <div className="grid gap-5">
      <SectionHeader
        eyebrow={`Permission catalog v${page.catalog.version}`}
        title="成员与权限"
        description="三人默认都是完整协作者。只有账号管理固定属于 Founder；其他能力可按人关闭或恢复。"
        actions={<span className="oc-tag">{page.users.length} 个账号</span>}
      />

      <form
        className="oc-surface grid gap-3 p-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] md:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          const input = { ...invite };
          void perform("invite", async () => {
            const result = await inviteMember(input);
            setInviteCode({ user: result.user.id, code: result.code });
            setInvite({ user_id: "", display_name: "" });
          });
        }}
      >
        <label className="ui-field">
          <span>账号 ID</span>
          <input required pattern="[a-z0-9][a-z0-9-]{1,31}" value={invite.user_id}
            onChange={(event) => setInvite((value) => ({ ...value, user_id: event.target.value }))}
            placeholder="例如 partner-li" autoComplete="off" />
          <small>小写字母、数字和连字符，创建后不更改。</small>
        </label>
        <label className="ui-field">
          <span>显示名称</span>
          <input value={invite.display_name}
            onChange={(event) => setInvite((value) => ({ ...value, display_name: event.target.value }))}
            placeholder="例如 Li" autoComplete="off" />
          <small>对方激活后即可获得完整协作者能力。</small>
        </label>
        <Button type="submit" variant="primary" isDisabled={busy === "invite"}>
          <UserPlus size={14} aria-hidden /> {busy === "invite" ? "正在邀请…" : "邀请 Partner"}
        </Button>
      </form>

      {inviteCode && (
        <div className="oc-surface grid gap-2 border-l-2 p-4" style={{ borderLeftColor: "var(--ok)" }} role="status">
          <div className="flex items-center gap-2 text-sm font-medium"><Check size={15} aria-hidden style={{ color: "var(--ok)" }} />{inviteCode.user} 的邀请码已生成</div>
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>邀请码只展示这一次。请通过独立、安全的渠道发给对方。</p>
          <div className="flex flex-wrap items-center gap-2">
            <code className="min-w-0 break-all rounded px-2 py-1 text-xs" style={{ background: "var(--panel2)" }}>{inviteCode.code}</code>
            <Button size="small" onPress={() => void navigator.clipboard.writeText(activationUrl)}><Copy size={13} aria-hidden />复制激活链接</Button>
            <Button size="small" variant="quiet" onPress={() => void navigator.clipboard.writeText(inviteCode.code)}>只复制邀请码</Button>
            <Button size="small" variant="quiet" onPress={() => setInviteCode(null)}>我已保存</Button>
          </div>
        </div>
      )}

      {error && <div className="oc-surface p-3 text-sm" role="alert" style={{ color: "var(--crit)" }}>{error}</div>}

      <section className="grid gap-3" aria-labelledby="capability-matrix-title">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 id="capability-matrix-title" className="m-0 text-sm font-semibold">能力矩阵</h3>
            <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>勾选即生效；已有登录无需退出。账号管理列由身份固定，不能委派。</p>
          </div>
          <Button size="small" variant="quiet" onPress={() => void reload()} isDisabled={Boolean(busy)}><RefreshCw size={13} aria-hidden />刷新</Button>
        </div>
        <div className="oc-surface overflow-x-auto">
          <table className="w-full min-w-[1050px] border-collapse text-xs">
            <thead>
              <tr style={{ borderBottom: "1px solid var(--line)" }}>
                <th className="sticky left-0 z-10 px-3 py-3 text-left font-medium" style={{ background: "var(--panel)" }}>成员</th>
                <th className="px-2 py-3 text-left font-medium">账号状态</th>
                {permissions.map((permission) => <PermissionHeading key={permission.id} permission={permission} />)}
                <th className="px-2 py-3 text-center font-medium" title="邀请、停用成员并修改能力权限">账号管理</th>
                <th className="px-3 py-3 text-right font-medium">安全操作</th>
              </tr>
            </thead>
            <tbody>
              {page.users.map((member) => (
                <MemberRow key={member.id} member={member} permissions={permissions} busy={busy}
                  perform={perform} onDevices={openDevices} />
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {devices && <MemberDevices member={devices.member} rows={devices.rows} busy={busy}
        error={deviceError} onClose={() => setDevices(null)} onRevoke={revokeDevice} />}
    </div>
  );
}

function PermissionHeading({ permission }: { permission: PermissionDefinition }) {
  return (
    <th className="max-w-28 px-2 py-3 text-center font-medium" title={permission.description}>
      <span className="inline-flex items-center gap-1">
        {permission.label}
        {permission.risk === "elevated" && <span className="h-1.5 w-1.5 rounded-full" style={{ background: "var(--warn)" }} aria-label="高影响能力" />}
      </span>
    </th>
  );
}

function MemberRow({ member, permissions, busy, perform, onDevices }: {
  member: AccountMember;
  permissions: PermissionDefinition[];
  busy: string;
  perform: (key: string, operation: () => Promise<unknown>) => Promise<void>;
  onDevices: (member: AccountMember) => Promise<void>;
}) {
  const locked = busy.startsWith(`${member.id}:`);
  return (
    <tr style={{ borderBottom: "1px solid var(--line)" }}>
      <th className="sticky left-0 z-[5] px-3 py-3 text-left" style={{ background: "var(--panel)" }}>
        <div className="font-medium" style={{ color: "var(--ink)" }}>{member.display_name || member.id}</div>
        <div className="mono mt-0.5 text-[10px] font-normal" style={{ color: "var(--muted)" }}>{member.id} · {member.role === "owner" ? "Founder" : "Partner"}</div>
      </th>
      <td className="px-2 py-3"><span className="oc-tag">{STATUS_LABEL[member.status]}</span></td>
      {permissions.map((permission) => {
        const checked = member.effective_permissions.includes(permission.id);
        return (
          <td key={permission.id} className="px-2 py-3 text-center">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[var(--accent)]"
              aria-label={`${member.display_name || member.id}：${permission.label}`}
              title={permission.description}
              checked={checked}
              disabled={locked}
              onChange={(event) => {
                const enabled = event.target.checked;
                const next = { ...member.permission_overrides };
                const defaultEnabled = permission.default_profiles.includes(member.permission_profile);
                if (enabled === defaultEnabled) delete next[permission.id];
                else next[permission.id] = enabled;
                void perform(`${member.id}:permission`, () => updateMemberPermissions({
                  user_id: member.id,
                  permission_profile: member.permission_profile,
                  permission_overrides: next,
                  expected_revision: member.permission_revision,
                }));
              }}
            />
          </td>
        );
      })}
      <td className="px-2 py-3 text-center"><input type="checkbox" checked={member.role === "owner"} disabled aria-label={`${member.id}：账号管理（固定）`} /></td>
      <td className="px-3 py-3">
        <div className="flex justify-end gap-1">
          <Button size="small" variant="quiet" isDisabled={locked}
            onPress={() => void onDevices(member)}>
            <Laptop size={12} aria-hidden />设备
          </Button>
          {member.role !== "owner" && (
            <Button size="small" variant={member.status === "suspended" ? "secondary" : "danger"}
              isDisabled={locked || member.status === "invited"}
              onPress={() => void perform(`${member.id}:status`, () => updateMemberStatus(
                member.id, member.status === "suspended" ? "active" : "suspended",
              ))}>
              {member.status === "suspended" ? "恢复" : "停用"}
            </Button>
          )}
          <Button size="small" variant="quiet" isDisabled={locked || member.status !== "active"}
            onPress={() => void perform(`${member.id}:sessions`, () => revokeMemberSessions(member.id))}>
            <LogOut size={12} aria-hidden />下线
          </Button>
        </div>
      </td>
    </tr>
  );
}

const CREDENTIAL_KIND_LABEL: Record<MemberCredential["kind"], string> = {
  hand: "工作设备",
  architecture: "架构访问",
  client: "设备管理",
  bootstrap: "临时安装",
};

function MemberDevices({ member, rows, busy, error, onClose, onRevoke }: {
  member: AccountMember;
  rows: MemberCredential[];
  busy: string;
  error: string;
  onClose: () => void;
  onRevoke: (credential: MemberCredential) => Promise<void>;
}) {
  const active = rows.filter((row) => !row.revoked);
  return (
    <section className="oc-surface grid gap-3 p-4" aria-labelledby="member-devices-title">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 id="member-devices-title" className="m-0 text-sm font-semibold">
            {member.display_name || member.id} 的设备与访问凭据
          </h3>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
            撤销只影响选中的设备，不会让此成员的其他登录下线。
          </p>
        </div>
        <Button size="small" variant="quiet" onPress={onClose} aria-label="关闭设备列表"><X size={13} aria-hidden /></Button>
      </div>
      {error && <div className="text-sm" role="alert" style={{ color: "var(--crit)" }}>{error}</div>}
      {active.length === 0 ? (
        <p className="m-0 text-sm" style={{ color: "var(--muted)" }}>当前没有有效设备或访问凭据。</p>
      ) : (
        <ul className="m-0 grid list-none gap-2 p-0 sm:grid-cols-2">
          {active.map((credential) => {
            const key = `${credential.kind}:${credential.label}`;
            const revoking = busy === `${member.id}:credential:${key}`;
            return (
              <li key={key} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 rounded border p-3"
                style={{ borderColor: "var(--line)" }}>
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium">{credential.label}</div>
                  <div className="mt-1 text-[11px]" style={{ color: "var(--muted)" }}>
                    {CREDENTIAL_KIND_LABEL[credential.kind]} · {credential.engine}
                    {credential.last_seen ? ` · 最近使用 ${displayTime(credential.last_seen)}` : " · 尚未连接"}
                  </div>
                </div>
                <Button size="small" variant="danger" isDisabled={Boolean(busy)}
                  onPress={() => void onRevoke(credential)}>
                  <ShieldOff size={12} aria-hidden />{revoking ? "撤销中…" : "撤销"}
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function displayTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? value : date.toLocaleString("zh-CN", { hour12: false });
}

function messageOf(reason: unknown): string {
  if (reason instanceof ApiError && reason.status === 409) return "页面中的权限版本已过期，已重新读取，请再操作一次。";
  if (reason instanceof ApiError && reason.status === 403) return "当前账号没有管理成员与权限的能力。";
  return reason instanceof Error ? reason.message : "操作失败，请稍后重试。";
}
