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
    }}>在官方站点管理 OC 账号 ↗</button> : !info.isError ? <p>这台 OC 没有设置官方账号站点的地址，所以这里没有入口。</p> : null}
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
    <p>这里有两个身份：你在这台 OC 里的成员身份，和你的官方 OC 账号。分享时，别人看到的发件人是你的官方 OC 账号。</p>
    {self.isPending ? <p role="status">正在读取当前成员身份…</p> : null}
    {self.isError ? <p role="alert">账号信息读取失败：{sharingFailure(self.error)} <button onClick={() => void self.refetch()}>重新读取</button></p> : null}
    {account ? <section><h2>在这台 OC 里</h2><dl>
      <div><dt>成员 ID</dt><dd><code>{account.id}</code></dd></div>
      <div><dt>名称</dt><dd>{self.data?.identity?.display_name || account.display_name || account.id}</dd></div>
      <div><dt>已验证登录邮箱</dt><dd>{self.data?.identity?.email || "未记录"}</dd></div>
      <div><dt>角色</dt><dd>{account.tenant_role || account.role}</dd></div>
      <div><dt>状态</dt><dd>{account.status}</dd></div>
      <div><dt>可见项目</dt><dd>{self.data?.projects.length ?? 0}</dd></div>
    </dl></section> : null}
    <section><h2>官方分享账号</h2>
      {status.isError ? <p role="alert">{sharingFailure(status.error)} <button onClick={() => void status.refetch()}>重新读取分享状态</button></p> : null}
      {status.data ? <><SharingAvailability status={status.data} />
        {status.data.account ? <dl><div><dt>OC 账号 ID（别人给你分享时填这个）</dt><dd><code>{status.data.account.id}</code></dd></div>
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
      if (!value.ok) throw new Error("没有确认撤销成功，请重新读取。");
      setSelected(null); setNotice("已撤销。其他设备和项目数据不受影响。");
      await client.invalidateQueries({ queryKey: accountCenterKeys.all });
    },
  });
  const rows = revocableAccountCredentials(credentials.data?.hands ?? []);
  return <article className="oc-account-object">
    <h1 tabIndex={-1} data-restoration-key="surface-title">账号绑定</h1>
    <section><h2>登录身份与实例归属</h2>
      <p>登录身份由官方账号验证。目前只有这台 OC 的所有者可以发送分享。</p>
      {status.data ? <SharingAvailability status={status.data} /> : null}
      {status.isError ? <p role="alert">{sharingFailure(status.error)}</p> : null}
      <OfficialAccountLink />
      <p>这里暂不支持绑定微信、GitHub、Outlook 等第三方账号。模型和工具的账号由各个 Agent 自己管理，不在这里。</p>
    </section>
    <section><h2>当前成员的设备与应用授权</h2>
      {credentials.isPending ? <p role="status">正在读取授权…</p> : null}
      {credentials.isError ? <p role="alert">{sharingFailure(credentials.error)} <button onClick={() => void credentials.refetch()}>重新读取</button></p> : null}
      {!credentials.isPending && !credentials.isError && !rows.length ? <p>目前没有可以撤销的授权。浏览器里的登录不列在这里，可从右上角退出。</p> : null}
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
      <h2>撤销「{selected?.label}」？</h2><p>撤销后它立即不能再访问这台 OC，要再用需要重新授权。项目、团队和其他设备的数据不受影响。</p>
      <button type="button" disabled={revoke.isPending} onClick={() => setSelected(null)}>取消</button>
      <button type="button" disabled={revoke.isPending || !selected} onClick={() => { if (selected) revoke.mutate(selected); }}>确认撤销</button>
      {revoke.isError ? <p role="alert">{sharingFailure(revoke.error)}</p> : null}
    </Dialog>
  </article>;
}
