import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { AccountCredential } from "@oc/contract/account";
import { accountCenterApi, accountCenterKeys, accountCenterQueries, revocableAccountCredentials } from "@/query/account-center.api";
import { sharingQueries } from "@/query/sharing.queries";
import { sharingFailure } from "@/query/sharing-model";
import { serverInfoQueries, safeOrigin } from "@/query/server-info.api";
import { useOperationMutation } from "@/query/operation-mutation";
import { getPlatformBridge } from "@/platform/runtime";
import { Dialog } from "@/ui/primitives";
import { SharingAvailability } from "./sharing-components";

export function OfficialAccountLink() {
  const info = useQuery(serverInfoQueries.get());
  const origin = safeOrigin(info.data?.official_origin);
  const [error, setError] = useState("");
  return <div>
    {info.isPending ? <p role="status">正在读取官方账号站点地址…</p> : origin ? <button type="button" onClick={() => {
      setError("");
      void getPlatformBridge().openAccount().catch((reason: unknown) => setError(sharingFailure(reason)));
    }}>在官方站点管理 OC 账号 ↗</button> : !info.isError ? <p>此实例未公布官方账号站点地址；不把私有业务请求代理到一个猜测的官方地址。</p> : null}
    {info.isError ? <p role="alert">官方站点地址读取失败：{sharingFailure(info.error)}</p> : null}
    {error ? <p role="alert">{error}</p> : null}
  </div>;
}

export function AccountInformation() {
  const self = useQuery(accountCenterQueries.self());
  const status = useQuery(sharingQueries.status());
  const account = self.data?.account;
  return <article className="oc-account-object">
    <h1 tabIndex={-1} data-restoration-key="surface-title">账号信息</h1>
    <p>官方 OC 账号与当前私有实例成员身份相互独立。成员 ID、邮箱或显示名都不会被客户端冒充为分享发送者。</p>
    {self.isPending ? <p role="status">正在读取当前成员身份…</p> : null}
    {self.isError ? <p role="alert">账号信息读取失败：{sharingFailure(self.error)} <button onClick={() => void self.refetch()}>重新读取</button></p> : null}
    {account ? <section><h2>当前私有实例成员</h2><dl>
      <div><dt>成员 ID</dt><dd><code>{account.id}</code></dd></div>
      <div><dt>名称</dt><dd>{self.data?.identity?.display_name || account.display_name || account.id}</dd></div>
      <div><dt>已验证登录邮箱</dt><dd>{self.data?.identity?.email || "本次会话未提供"}</dd></div>
      <div><dt>实例角色</dt><dd>{account.tenant_role || account.role}</dd></div>
      <div><dt>状态</dt><dd>{account.status}</dd></div>
      <div><dt>可见项目</dt><dd>{self.data?.projects.length ?? 0}</dd></div>
    </dl></section> : null}
    <section><h2>官方分享账号</h2>
      {status.isError ? <p role="alert">{sharingFailure(status.error)} <button onClick={() => void status.refetch()}>重新读取分享状态</button></p> : null}
      {status.data ? <><SharingAvailability status={status.data} />
        {status.data.account ? <dl><div><dt>OC 账号 ID（收件地址）</dt><dd><code>{status.data.account.id}</code></dd></div>
          <div><dt>名称</dt><dd>{status.data.account.display_name}</dd></div><div><dt>邮箱</dt><dd>{status.data.account.email}</dd></div></dl> : null}</> : null}
      <OfficialAccountLink />
    </section>
  </article>;
}

const KIND_LABEL: Readonly<Record<string, string>> = { app_session: "桌面设备会话", oauth_mcp: "OAuth Agent 授权", hand: "Agent 程序密钥", architecture: "架构接入密钥", client: "设备工作负载凭据" };

export function AccountBindings() {
  const client = useQueryClient();
  const credentials = useQuery(accountCenterQueries.credentials());
  const status = useQuery(sharingQueries.status());
  const [selected, setSelected] = useState<AccountCredential | null>(null);
  const [notice, setNotice] = useState("");
  const revoke = useOperationMutation({
    mutationFn: (row: AccountCredential) => accountCenterApi.revoke(row),
    retry: false,
    onSuccess: async (value) => {
      if (!value.ok) throw new Error("服务器未确认撤销，请重新读取。");
      setSelected(null); setNotice("服务器已确认撤销；不影响其他设备和项目数据。");
      await client.invalidateQueries({ queryKey: accountCenterKeys.all });
    },
  });
  const rows = revocableAccountCredentials(credentials.data?.hands ?? []);
  return <article className="oc-account-object">
    <h1 tabIndex={-1} data-restoration-key="surface-title">账号绑定</h1>
    <section><h2>登录身份与实例归属</h2>
      <p>登录身份由现有官方身份流程验证；私有实例成员角色不是全局官方账号绑定。首期分享仅对服务端安全验证的实例所有者启用。</p>
      {status.data ? <SharingAvailability status={status.data} /> : null}
      {status.isError ? <p role="alert">{sharingFailure(status.error)}</p> : null}
      <OfficialAccountLink />
      <p>此处不声称已支持任意微信、GitHub、Outlook 等第三方账号连接；模型供应商和工具凭据仍由 Agent 自行管理。</p>
    </section>
    <section><h2>当前成员的设备与应用授权</h2>
      {credentials.isPending ? <p role="status">正在读取授权…</p> : null}
      {credentials.isError ? <p role="alert">{sharingFailure(credentials.error)} <button onClick={() => void credentials.refetch()}>重新读取</button></p> : null}
      {!credentials.isPending && !credentials.isError && !rows.length ? <p>没有有效的可撤销授权记录。浏览器 Cookie 会话不在此凭据目录里，可从右上角退出。</p> : null}
      <ul className="oc-account-bindings">{rows.map((row) => <li key={`${row.kind}:${row.label}`}>
        <div><strong>{row.label}</strong><p>{KIND_LABEL[row.kind] || row.kind} · {row.engine}</p>
          {row.machine_ref ? <p><code>{row.machine_ref}</code></p> : null}
          <small>建立：{row.issued_at || "未知"} · 最近使用：{row.last_seen || "未报告"} · 到期：{row.expires_at || "未设置"}</small></div>
        <button type="button" disabled={revoke.isPending} onClick={() => setSelected(row)}>撤销此授权</button>
      </li>)}</ul>
      {notice ? <p role="status">{notice}</p> : null}
      {revoke.isError ? <p role="alert">{sharingFailure(revoke.error)}</p> : null}
    </section>
    <Dialog open={selected !== null} title="撤销此设备或应用的授权？" onOpenChange={(open) => { if (!open && !revoke.isPending) setSelected(null); }}>
      <h2>撤销「{selected?.label}」？</h2><p>此授权将立即不能访问当前实例，需要重新授权；不会删除项目、团队或其他设备的数据。</p>
      <button type="button" disabled={revoke.isPending} onClick={() => setSelected(null)}>取消</button>
      <button type="button" disabled={revoke.isPending || !selected} onClick={() => { if (selected) revoke.mutate(selected); }}>确认撤销</button>
      {revoke.isError ? <p role="alert">{sharingFailure(revoke.error)}</p> : null}
    </Dialog>
  </article>;
}
