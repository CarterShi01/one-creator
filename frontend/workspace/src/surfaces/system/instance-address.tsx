import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { InstanceAddress } from "@oc/contract/instance-address";
import { F10SettingsAdmission } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { safeOrigin, serverInfoQueries, systemApi, systemQueries } from "@/query";
import { Dialog } from "@/ui/primitives";


/** The server answers `<code>: <sentence for the person>`. */
function rejection(error: unknown): { readonly code: string; readonly message: string } {
  const text = error instanceof Error ? error.message : "请求没有完成";
  const match = /^([a-z_]+): (.+)$/s.exec(text);
  return match ? { code: match[1] ?? "", message: match[2] ?? text } : { code: "", message: text };
}

function day(value: string): string {
  return new Date(value).toLocaleString("zh-CN", { hour12: false });
}

function CertificateLine({ address }: { readonly address: InstanceAddress }) {
  const certificate = address.certificate;
  if (!certificate) return <dd>还没有拿到证书。刚换地址后通常需要一两分钟；如果一直没有，请确认服务器的 80 和 443 端口对外开放。</dd>;
  return <dd data-valid={certificate.valid}>{certificate.valid ? "有效" : "已过期"}，到期时间 {day(certificate.not_after)}，由 {certificate.issuer || "证书机构"} 签发。OC 会自动续期，不需要你操作。</dd>;
}

export function InstanceAddressSurface({ navigation, canonicalHref }: { readonly navigation: ReactNode; readonly canonicalHref: string }) {
  const query = useQuery(systemQueries.address());
  // The official site is whatever this OC was deployed with (06-F10 / 08-D11).
  const official = safeOrigin(useQuery(serverInfoQueries.get()).data?.official_origin);
  const [host, setHost] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [moved, setMoved] = useState<InstanceAddress | null>(null);
  const change = useMutation({
    mutationFn: ({ target, acknowledge }: { readonly target: string; readonly acknowledge: boolean }) =>
      systemApi.changeAddress({ public_host: target, ...(acknowledge ? { acknowledge_mismatch: true } : {}) }),
    onSuccess: (result) => {
      setConfirming(null);
      if (result.changed) { setMoved(result); setHost(""); } else void query.refetch();
    },
  });
  const frame = (primary: ReactNode, meta: ReactNode, evidence?: ReactNode) => <F10SettingsAdmission label="访问地址"
    route={{ canonicalHref, restorationKey: "instance-address-title" }}
    identity={<IdentityBand eyebrow="System · Address" title="访问地址" meta={meta} />}
    tertiaryNavigation={navigation} primary={primary} evidence={evidence} />;

  if (query.isPending) return frame(<section className="oc-m6-address" role="status"><p>正在读取访问地址…</p></section>, <span>读取中</span>);
  if ((query.isError && query.data === undefined)) return frame(<section className="oc-m6-address" role="alert"><p>没有读到访问地址：{rejection(query.error).message}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>, <span>读取失败</span>);
  const address = query.data;

  if (moved) {
    const next = `https://${moved.pending_host ?? moved.public_host ?? ""}`;
    return frame(<section className="oc-m6-address" id="instance-address-title" tabIndex={-1}>
      <div className="oc-m6-address-moved" role="status">
        <h2>OC 正在换到新地址</h2>
        <p>服务会自动重新启动并申请新证书，通常需要一到两分钟。这个页面所在的旧地址随后会停止响应。</p>
        <p><a href={next}>{next}</a></p>
        <ul>
          <li>稍等片刻后打开上面的新地址，重新登录。</li>
          <li>已经接入的 Agent 和其他设备，需要改用新地址重新连接一次。</li>
          <li>如果新地址一直打不开，在服务器上运行 <code>sudo contextoctopus address {address.public_host}</code> 可以换回原来的地址。</li>
        </ul>
      </div>
    </section>, <span>正在切换到 {moved.pending_host ?? moved.public_host}</span>);
  }

  if (address.placement !== "private-cloud") {
    return frame(<section className="oc-m6-address" id="instance-address-title" tabIndex={-1}>
      <header><h2>这是本地版</h2><p>OC 只在这台电脑上运行，只有这台电脑上的应用和 Agent 能访问它，不对外开放任何端口。</p></header>
      <dl><dt>当前地址</dt><dd><code>{address.origin ?? "—"}</code></dd></dl>
      <p>想用手机、其他电脑，或者运行在云端的 Agent 访问 OC，需要把 OC 装到你自己的云服务器上。数据可以用「备份」导出后在服务器上恢复。{official ? <a href={`${official}/#linux-headless`} target="_blank" rel="noreferrer">查看服务器安装方法</a> : null}</p>
    </section>, <span>本地版 · 仅本机可访问</span>);
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const target = host.trim();
    if (target) { change.reset(); setConfirming(target); }
  };
  const failure = change.isError ? rejection(change.error) : null;
  const failed = address.last_change && !address.last_change.applied ? address.last_change : null;
  return frame(<section className="oc-m6-address" id="instance-address-title" tabIndex={-1}>
    <header><h2>你的 OC 在这个地址</h2><p>浏览器、手机和 Agent 都通过它访问。可以直接用服务器的公网 IP，也可以换成你自己的域名。</p></header>
    <dl>
      <dt>当前地址</dt><dd><code>{address.origin}</code>（{address.address_kind === "ip" ? "服务器公网 IP" : "自己的域名"}）</dd>
      <dt>HTTPS 证书</dt><CertificateLine address={address} />
    </dl>
    {address.pending_host ? <p role="status">已收到换到 <code>{address.pending_host}</code> 的请求，正在切换。</p> : null}
    {failed ? <p role="alert">上一次换到 <code>{failed.public_host}</code> 没有成功：{failed.error}</p> : null}
    {address.can_change ? <>
      <form onSubmit={submit}>
        <label>换成新的地址<input required value={host} placeholder="例如 oc.example.com 或 203.0.113.10" autoComplete="off" spellCheck={false}
          onChange={(event) => setHost(event.target.value)} /></label>
        <button type="submit" disabled={change.isPending || Boolean(address.pending_host)}>更换地址</button>
      </form>
      <p className="oc-m6-address-note">用域名之前，请先在域名服务商那里把它解析到这台服务器。不需要写 https:// 和端口。</p>
      {confirming ? <Dialog open className="oc-m6-member-reset-preview" role="alertdialog" title="确认更换访问地址"
        onOpenChange={(open) => { if (!open && !change.isPending) { setConfirming(null); change.reset(); } }}>
        <div><strong>把访问地址换成 {confirming}？</strong><p>OC 会重新启动约一到两分钟。之后所有人都要在新地址重新登录，已接入的 Agent 和设备需要用新地址重新连接。</p>
          {failure ? <p role="alert">{failure.message}</p> : null}</div>
        <span>
          <button type="button" disabled={change.isPending} onClick={() => { setConfirming(null); change.reset(); }}>取消</button>
          {failure?.code === "address_mismatch"
            ? <button type="button" disabled={change.isPending} onClick={() => change.mutate({ target: confirming, acknowledge: true })}>{change.isPending ? "正在提交…" : "仍然更换"}</button>
            : <button type="button" disabled={change.isPending} onClick={() => change.mutate({ target: confirming, acknowledge: false })}>{change.isPending ? "正在提交…" : failure ? "重试" : "确认更换"}</button>}
        </span>
      </Dialog> : null}
    </> : <p className="oc-m6-address-note">只有 OC 的管理员可以更换访问地址。</p>}
  </section>,
  <span>私有云版 · {address.address_kind === "ip" ? "公网 IP" : "自有域名"}</span>,
  <EvidenceFooter observedAt={new Date().toISOString()} items={[{ label: "证书", value: "由这台服务器直接向证书机构申请" }, { label: "官方参与", value: "无" }]} />);
}
