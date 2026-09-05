import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AdmissionGate } from "@/app/shell/CockpitNextApplication";
import { deviceAuthorizationApi, probeApi } from "@/query/api-client";
import "./device-setup.css";

const agentNames = { pi: "Pi", codex: "Codex", claude: "Claude" } as const;

function codeFromLocation(): string {
  return (new URLSearchParams(window.location.search).get("code") ?? "").trim().toUpperCase();
}

function SetupInstructions() {
  return <main className="oc-device-setup oc-device-setup--instructions">
    <section className="oc-device-setup__sheet">
      <header><span>OC / SETUP</span><h1>让当前 Agent 接入 OC</h1></header>
      <p>回到已经安装并登录的 Pi、Codex 或 Claude，发送下面这句话即可。Agent 会完成安装；账号授权只会在浏览器里发生。</p>
      <blockquote>请按照 https://oc.enjoyapier.cloud/setup 把当前 Agent 和这台机器接入 OC。</blockquote>
      <p className="oc-device-setup__boundary">OC 不会扫描或接管已经存在的裸对话。接入完成后，从当前项目目录重新通过 OC 打开 Agent，新的现场才会出现在 Cockpit。</p>
    </section>
  </main>;
}

function Approval({ code }: { readonly code: string }) {
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const request = useQuery({
    queryKey: ["account", "device-authorization", code],
    queryFn: ({ signal }) => deviceAuthorizationApi.get(code, signal),
    retry: false,
  });
  const detail = request.data;
  const done = approved || detail?.state === "approved";
  const approve = async () => {
    setBusy(true); setFailure("");
    try {
      await deviceAuthorizationApi.approve(code);
      setApproved(true);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : "授权未完成，请重试。");
    } finally { setBusy(false); }
  };

  if (request.isPending) return <main className="oc-device-setup"><section className="oc-device-setup__state" aria-busy="true"><span>{code}</span><h1>正在读取接入请求</h1><p>确认它仍在十分钟有效期内。</p></section></main>;
  if (request.isError || !detail) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>REQUEST EXPIRED</span><h1>这个接入请求已失效</h1><p>回到 Agent，让它重新执行 OC 接入即可。无需清理已经完成的步骤。</p></section></main>;

  return <main className="oc-device-setup">
    <aside className="oc-device-setup__identity" aria-label="接入请求身份">
      <a href="/">OC</a>
      <div><span>PAIRING CODE</span><strong>{detail.user_code}</strong></div>
      <p>这串代码必须与 Agent 中显示的一致。</p>
    </aside>
    <section className="oc-device-setup__sheet">
      <header><span>{done ? "CONNECTED" : "ONE ACCOUNT · ONE APPROVAL"}</span><h1>{done ? "已允许这台机器接入" : "允许这台机器接入 OC？"}</h1></header>
      <dl>
        <div><dt>机器</dt><dd>{detail.machine_label}</dd></div>
        <div><dt>Agent</dt><dd>{agentNames[detail.agent]}</dd></div>
        <div><dt>项目</dt><dd>{detail.project_hint ?? "暂不关联"}<small>{detail.project_hint ? "仅作建议，不影响接入" : "以后可在项目里关联"}</small></dd></div>
      </dl>
      {done
        ? <div className="oc-device-setup__success"><strong>授权已送达</strong><p>可以关闭本页。Agent 会继续安装并连接；完成后按它的提示重新打开当前现场。</p></div>
        : <><p className="oc-device-setup__boundary">只允许这台机器连接并运行 OC。密码不会交给 Agent，其他机器也不能复用本机授权。</p><button type="button" onClick={() => void approve()} disabled={busy}>{busy ? "正在允许…" : "允许接入"}</button></>}
      {failure ? <p className="oc-device-setup__error" role="alert">{failure}</p> : null}
    </section>
  </main>;
}

export function DeviceSetupApplication() {
  const code = codeFromLocation();
  const principal = useQuery({ queryKey: ["probe", "principal"], queryFn: ({ signal }) => probeApi.principal(signal) });
  if (!code) return <SetupInstructions />;
  if (principal.isPending) return <main className="oc-device-setup"><section className="oc-device-setup__state" aria-busy="true"><span>OC ACCOUNT</span><h1>正在确认登录</h1></section></main>;
  if (principal.isError) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>CONNECTION</span><h1>暂时无法确认 OC 账号</h1><button type="button" onClick={() => void principal.refetch()}>重新连接</button></section></main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate onDone={() => void principal.refetch()} />;
  return <Approval code={code} />;
}
