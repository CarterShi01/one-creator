import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { InstanceAddress } from "@oc/contract/instance-address";
import { systemApi, systemQueries } from "@/query";
import { Dialog } from "@/ui/primitives";


/** The server answers `<code>: <sentence for the person>`. */
function rejection(error: unknown): { readonly code: string; readonly message: string } {
  const text = error instanceof Error ? error.message : "请求没有完成";
  const match = /^([a-z_]+): (.+)$/s.exec(text);
  return match ? { code: match[1] ?? "", message: match[2] ?? text } : { code: "", message: text };
}

export function day(value: string): string {
  return new Date(value).toLocaleString("zh-CN", { hour12: false });
}

export function CertificateLine({ address }: { readonly address: InstanceAddress }) {
  const certificate = address.certificate;
  if (!certificate) return <span>还没有拿到证书。刚换地址后通常需要一两分钟；如果一直没有，请确认服务器的 80 和 443 端口对外开放。</span>;
  return <span data-valid={certificate.valid}>{certificate.valid ? "有效" : "已过期"}，到期时间 {day(certificate.not_after)}，由 {certificate.issuer || "证书机构"} 签发。OC 会自动续期，不需要你操作。</span>;
}

/**
 * 主机 › 概览 › 位置: change the address of a host on the person's own server.
 * Opens in place under the 位置 row; a change restarts the host, so it is confirmed first.
 */
export function AddressEditor({ address, onClose }: { readonly address: InstanceAddress; readonly onClose: () => void }) {
  const query = useQuery(systemQueries.address());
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

  if (moved) {
    const next = `https://${moved.pending_host ?? moved.public_host ?? ""}`;
    return <section className="oc-m6-address-moved" role="status" aria-label="正在更换访问地址">
      <h2>这台主机正在换到新地址</h2>
      <p>服务会自动重新启动并申请新证书，通常需要一到两分钟。这个页面所在的旧地址随后会停止响应。</p>
      <p><a href={next}>{next}</a></p>
      <ul>
        <li>稍等片刻后打开上面的新地址，重新登录。</li>
        <li>已经接入的 Agent 和其他设备，需要改用新地址重新连接一次。</li>
        <li>如果新地址一直打不开，在服务器上运行 <code>sudo contextoctopus address {address.public_host}</code> 可以换回原来的地址。</li>
      </ul>
    </section>;
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const target = host.trim();
    if (target) { change.reset(); setConfirming(target); }
  };
  const failure = change.isError ? rejection(change.error) : null;
  return <section className="oc-host-address" aria-label="修改访问地址">
    {address.can_change ? <>
      <form onSubmit={submit}>
        <label>换成新的地址<input required value={host} placeholder="例如 oc.example.com 或 203.0.113.10" autoComplete="off" spellCheck={false}
          onChange={(event) => setHost(event.target.value)} /></label>
        <button type="submit" disabled={change.isPending || Boolean(address.pending_host)}>更换地址</button>
        <button type="button" className="quiet" onClick={onClose}>取消</button>
      </form>
      <p className="oc-m6-address-note">可以直接用服务器的公网 IP，也可以换成你自己的域名。用域名之前，请先在域名服务商那里把它解析到这台服务器。不需要写 https:// 和端口。</p>
      {confirming ? <Dialog open className="oc-m6-member-reset-preview" role="alertdialog" title={`把这台主机的地址换成 ${confirming}？`}
        onOpenChange={(open) => { if (!open && !change.isPending) { setConfirming(null); change.reset(); } }}>
        <div><strong>把这台主机的地址换成 {confirming}？</strong><p>这台主机会重新启动约一到两分钟。之后所有人都要在新地址重新登录，已接入的 Agent 和设备需要用新地址重新连接。项目和数据不受影响。</p>
          {failure ? <p role="alert">{failure.message}</p> : null}</div>
        <span>
          <button type="button" disabled={change.isPending} onClick={() => { setConfirming(null); change.reset(); }}>取消</button>
          {failure?.code === "address_mismatch"
            ? <button type="button" disabled={change.isPending} onClick={() => change.mutate({ target: confirming, acknowledge: true })}>{change.isPending ? "正在提交…" : "仍然更换"}</button>
            : <button type="button" disabled={change.isPending} onClick={() => change.mutate({ target: confirming, acknowledge: false })}>{change.isPending ? "正在提交…" : failure ? "重试" : "更换地址"}</button>}
        </span>
      </Dialog> : null}
    </> : <p className="oc-m6-address-note">只有这台主机的管理员可以更换访问地址。</p>}
  </section>;
}
