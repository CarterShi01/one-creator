import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, deviceAuthorizationApi, probeApi } from "@/query/api-client";
import { ACCOUNT_HOME_PATH, PRODUCT_NAME } from "@/platform/product-entry";
import { BrandMark } from "@/ui/primitives";
import { useOfficialOrigin } from "@/app/chrome/official-links";
import { validateAgentSetup } from "@oc/contract/agent-setup";
import "./device-setup.css";

const agentNames = { pi: "Pi", codex: "Codex", claude: "Claude" } as const;

function requestFromLocation(): string {
  const query = new URLSearchParams(window.location.search);
  return (query.get("request") ?? query.get("code") ?? "").trim().toUpperCase();
}

function SetupInstructions() {
  const officialOrigin = useOfficialOrigin();
  const [copied, setCopied] = useState(false);
  const [copyFailure, setCopyFailure] = useState("");
  const setup = useQuery({
    queryKey: ["public", "agent-setup"],
    queryFn: async ({ signal }) => {
      const response = await fetch("/api/setup", { signal, credentials: "omit", redirect: "error",
        headers: { accept: "application/json" } });
      if (!response.ok || !response.headers.get("content-type")?.startsWith("application/json")) {
        throw new Error("setup_unavailable");
      }
      const payload = await response.text();
      if (new TextEncoder().encode(payload).length > 32 * 1024) throw new Error("invalid_setup_contract");
      return validateAgentSetup(JSON.parse(payload), window.location.origin);
    },
    retry: false,
  });
  const contract = setup.data;
  const instruction = contract ? `请先读取 ${contract.contract_url} 的机器可读安装合同，并核对 OC 地址 ${contract.oc_origin}。识别你自己的产品、操作系统和已有安装：若匹配 entry_targets，先按模板完成 MCP OAuth，再严格按 default_install_tier 决定是否引导我另行授权通知 Adapter；connected 或 conditional 不得自行升级，办公产品不得安装 Provider Host。若属于本机 executable Agent，再执行已验证的 OC Client 安装器；只有我明确同意才使用 --managed --confirmed，否则使用 --mcp-only。不要让 OC 桌面发现或安装 Agent，不索取或传递我的密码、登录凭据、工作负载令牌或供应商 secret。软件或 Provider 不可用时明确报告，不编造成功。完成后分别说明 MCP、通知和 Session 管控三项的真实状态。` : "";
  const copy = async () => {
    try { await navigator.clipboard.writeText(instruction); setCopied(true); setCopyFailure(""); }
    catch { setCopyFailure("浏览器未允许自动复制，请手动选择指令复制。"); }
  };
  return <main className="oc-device-setup oc-device-setup--instructions">
    <section className="oc-device-setup__sheet">
      <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH} aria-label={PRODUCT_NAME}><BrandMark /></a>
      <header><span>同一个 OC · 每个 Agent 各自授权</span><h1>把指令交给你现有的 Agent</h1></header>
      <p>Agent 识别自己的环境并执行安装器，主动把当前 Agent 和所在机器接入所选 OC。只运行 Agent 的机器不需要安装 OC 桌面应用。</p>
      {setup.isPending ? <p aria-busy="true">正在读取这份 OC 的安装合同…</p> : null}
      {setup.isError ? <div role="alert"><p>安装合同暂不可用。请重试或检查所选 OC 地址；不要根据文档猜测安装命令。</p><button type="button" onClick={() => void setup.refetch()}>重试安装合同</button></div> : null}
      {contract ? <>
        <p>所选 OC：<strong>{contract.oc_origin}</strong></p>
        <a href={contract.contract_url}>机器可读安装合同（JSON）</a>
        {contract.software.state === "unavailable" ? <p role="alert">安装软件不可用：{contract.software.reason}。当前不能执行安装，请稍后重试。</p> : <>
          <blockquote>{instruction}</blockquote>
          <button type="button" onClick={() => void copy()}>{copied ? "已复制指令" : "复制给 Agent 的指令"}</button>
          {copyFailure ? <p role="alert">{copyFailure}</p> : null}
        </>}
        <section id="resident" aria-labelledby="setup-consent"><h2 id="setup-consent">MCP 与执行授权是两件事</h2>
          <p>MCP：{contract.consent.mcp.scope}</p>
          <p>可选 Provider Host：{contract.consent.host.scope}。只有单独明确同意后才使用 --managed --confirmed；不启用时使用 --mcp-only。</p>
          {contract.provider.state === "unavailable" ? <p role="status">Provider 暂不可用。MCP 接入不依赖 Provider，托管执行尚未就绪。</p> : null}
          <p>在浏览器核对 /link 请求，只把一次性验证码交回发起请求的 Agent。登录桌面、加入成员和授权机器执行彼此独立。</p>
        </section>
        <details><summary>Agent 安装入口与平台要求</summary>
          {contract.platforms.map((platform) => <section key={platform.platform}><h3>{platform.platform}</h3>
            <a href={platform.readme_url}>安装说明</a>
            <ul>{platform.requirements.map((item) => <li key={item}>{item}</li>)}</ul>
            {platform.bootstrap_command ? <pre><code>{platform.bootstrap_command}</code></pre> : null}
            {platform.enrollment_command ? <pre><code>{platform.enrollment_command}</code></pre> : null}
          </section>)}
        </details>
        <section aria-labelledby="setup-sessions"><h2 id="setup-sessions">下一次 Session 的能力边界</h2>
          <p>MCP 配置生效可能需要新建 Agent Session。MCP 已连接、Host 在线，不等于原生 IDE / CLI 的新对话已自动纳管。</p>
          {contract.entry_targets?.length ? <><p>桌面 Agent 按三档接入：connected 只连接 MCP；notified 可接收 OC 提醒但不受控；managed 才允许 OC 管理声明的 Session。</p>
            <ul>{contract.entry_targets.map((target) => <li key={target.id}>{target.label}：默认 {target.default_install_tier}；通知为 {target.notification.state === "supported" ? target.notification.mode : target.notification.state === "conditional" ? `${target.notification.mode}（条件式）` : "不支持"}；Session 管控{target.management.state === "supported" ? "支持" : "不支持"}。</li>)}</ul></> : null}
          <ul>{contract.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
          <ul>{contract.agents.map((agent) => <li key={agent.name}>{agent.label}：MCP 支持；{agent.managed_entry ? `受控启动入口 ${agent.managed_entry}` : "无受控启动入口"}；原生日常 Session 自动捕获{agent.native_daily_sessions === "unsupported" ? "不支持" : "未验证"}。</li>)}</ul>
        </section>
      </> : null}
      <p>Linux 无头机器使用同一 Agent 接入合同；中心部署复用 Deployment 安装路径。没有 Linux 桌面下载或开机自动恢复保证。</p>
      {officialOrigin ? <p><a href={`${officialOrigin}/#linux-headless`}>Linux 中心部署与无头 Agent 说明</a> · <a href={`${officialOrigin}/#downloads`}>Windows / Mac 桌面下载</a></p> : null}
    </section>
  </main>;
}

function ConnectionLogin() {
  const returnTo = `${window.location.pathname}${window.location.search}`;
  const loginUrl = admissionApi.loginUrl(returnTo);
  return <main className="oc-device-setup">
    <section className="oc-device-setup__sheet">
      <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH} aria-label={PRODUCT_NAME}><BrandMark /></a>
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
      <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH} aria-label={PRODUCT_NAME}><BrandMark /></a>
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

function DeviceApprovalApplication({ requestCode }: { readonly requestCode: string }) {
  const principal = useQuery({ queryKey: ["probe", "principal"], queryFn: ({ signal }) => probeApi.principal(signal) });
  if (!requestCode) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>OC</span><h1>连接链接不完整</h1><p>请使用 Agent 给出的完整链接。</p></section></main>;
  if (principal.isPending) return <main className="oc-device-setup"><section className="oc-device-setup__state" aria-busy="true"><span>OC</span><h1>正在确认登录</h1></section></main>;
  if (principal.isError) return <main className="oc-device-setup"><section className="oc-device-setup__state" role="alert"><span>OC</span><h1>暂时无法连接 OC</h1><button type="button" onClick={() => void principal.refetch()}>重试</button></section></main>;
  if (principal.data.login_required && !principal.data.authed) return <ConnectionLogin />;
  return <Approval requestCode={requestCode} />;
}

export function DeviceSetupApplication() {
  const requestCode = requestFromLocation();
  useEffect(() => { document.title = window.location.pathname === "/setup" ? "Agent 主动接入 · OC" : "连接开发机 · OC"; }, []);
  if (!requestCode && window.location.pathname === "/setup") return <SetupInstructions />;
  return <DeviceApprovalApplication requestCode={requestCode} />;
}
