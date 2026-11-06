import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, deviceAuthorizationApi, probeApi } from "@/query/api-client";
import { ACCOUNT_HOME_PATH, PRODUCT_MARK, PRODUCT_WEBSITE_URL } from "@/platform/product-entry";
import "./device-setup.css";

const agentNames = { pi: "Pi", codex: "Codex", claude: "Claude" } as const;

function requestFromLocation(): string {
  const query = new URLSearchParams(window.location.search);
  return (query.get("request") ?? query.get("code") ?? "").trim().toUpperCase();
}

function SetupInstructions() {
  return <main className="oc-device-setup oc-device-setup--instructions">
    <section className="oc-device-setup__sheet">
      <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH}>{PRODUCT_MARK}</a>
      <header><span>同一个 OC · 每台电脑各自授权</span><h1>把这台电脑接入 OC</h1></header>
      <p>安装并打开 OC，选择「加入已有 OC」，填写这份 OC 可访问的地址。再在应用内选择本机 Agent；是否接受工作委托另行确认。</p>
      <a className="oc-device-setup__login" href="contextoctopus://open">打开 OC 应用</a>
      <p><a href={`${PRODUCT_WEBSITE_URL}/#downloads`}>还没安装？下载 Windows / Mac 版</a></p>
      <details><summary>高级：通过现有 Agent 的命令行接入</summary>
        <p>已经使用 OC CLI 的开发者仍可沿用设备授权流程。在当前 Agent 中执行以下指令：</p>
        <blockquote>请按照 {window.location.origin}/setup 把当前 Agent 和这台机器接入 OC。</blockquote>
        <p>核对浏览器请求后，把一次性验证码交回刚才的 Agent。不要分享账户密码或登录凭据。</p>
      </details>
    </section>
  </main>;
}

function ConnectionLogin() {
  const returnTo = `${window.location.pathname}${window.location.search}`;
  const loginUrl = admissionApi.loginUrl(returnTo);
  return <main className="oc-device-setup">
    <section className="oc-device-setup__sheet">
      <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH}>{PRODUCT_MARK}</a>
      <header><span>连接开发机</span><h1>登录并继续</h1></header>
      <p>使用你登录 ContextOctopus 的同一个 Google 账号或邮箱。Agent 不会接触你的登录凭据。</p>
      <a className="oc-device-setup__login" href={loginUrl}>登录并继续</a>
    </section>
  </main>;
}

function Approval({ requestCode }: { readonly requestCode: string }) {
  const [authorizationCode, setAuthorizationCode] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const request = useQuery({
    queryKey: ["account", "device-authorization", requestCode],
    queryFn: ({ signal }) => deviceAuthorizationApi.get(requestCode, signal),
    retry: false,
  });
  const detail = request.data;
  const approve = async () => {
    setBusy(true); setFailure(""); setCopied(false);
    try {
      const result = await deviceAuthorizationApi.approve(requestCode);
      setAuthorizationCode(result.authorization_code);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : "连接未完成，请重试。");
    } finally { setBusy(false); }
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(authorizationCode);
      setCopied(true);
    } catch {
      setFailure("浏览器未允许自动复制，请手动选择验证码复制。");
    }
  };

  if (request.isPending) return <main className="oc-device-setup"><section className="oc-device-setup__state" aria-busy="true"><span>OC</span><h1>正在读取连接请求</h1></section></main>;
  if (request.isError || !detail) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>OC</span><h1>连接链接已失效</h1><p>回到 Agent，让它重新执行 OC 接入即可。</p></section></main>;

  return <main className="oc-device-setup">
    <section className="oc-device-setup__sheet">
      <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH}>{PRODUCT_MARK}</a>
      {authorizationCode ? <>
        <header><span>连接已允许</span><h1>复制一次性验证码</h1></header>
        <p>把下面的验证码粘贴回刚才的 Agent。验证码只能使用一次。</p>
        <code className="oc-device-setup__code" aria-live="polite">{authorizationCode}</code>
        <button type="button" onClick={() => void copy()}>{copied ? "已复制" : "复制验证码"}</button>
        <p className="oc-device-setup__note">粘贴后可以关闭本页，Agent 会继续完成安装和连接。</p>
      </> : <>
        <header><span>连接开发机</span><h1>允许连接这台机器？</h1></header>
        <p>确认这是你刚刚在 Agent 中发起的连接。</p>
        <dl>
          <div><dt>机器</dt><dd>{detail.machine_label}</dd></div>
          <div><dt>Agent</dt><dd>{agentNames[detail.agent]}</dd></div>
        </dl>
        <p className="oc-device-setup__note">只授权这台机器和当前 Agent。其他 Agent、项目和已有对话不会被接管。</p>
        <button type="button" onClick={() => void approve()} disabled={busy}>{busy ? "正在允许…" : detail.state === "approved" ? "重新生成验证码" : "允许连接"}</button>
      </>}
      {failure ? <p className="oc-device-setup__error" role="alert">{failure}</p> : null}
    </section>
  </main>;
}

export function DeviceSetupApplication() {
  const requestCode = requestFromLocation();
  const principal = useQuery({ queryKey: ["probe", "principal"], queryFn: ({ signal }) => probeApi.principal(signal) });
  useEffect(() => { document.title = "连接开发机 · OC"; }, []);
  if (!requestCode && window.location.pathname === "/setup") return <SetupInstructions />;
  if (!requestCode) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>OC</span><h1>连接链接不完整</h1><p>请使用 Agent 给出的完整链接。</p></section></main>;
  if (principal.isPending) return <main className="oc-device-setup"><section className="oc-device-setup__state" aria-busy="true"><span>OC</span><h1>正在确认登录</h1></section></main>;
  if (principal.isError) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>OC</span><h1>暂时无法连接 OC</h1><button type="button" onClick={() => void principal.refetch()}>重试</button></section></main>;
  if (principal.data.login_required && !principal.data.authed) return <ConnectionLogin />;
  return <Approval requestCode={requestCode} />;
}
