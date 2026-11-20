import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, deviceAuthorizationApi, probeApi } from "@/query/api-client";
import { ACCOUNT_HOME_PATH, PRODUCT_NAME } from "@/platform/product-entry";
import { BrandMark } from "@/ui/primitives";
import { useOfficialOrigin } from "@/app/chrome/official-links";
import { validateAgentSetup, type AgentDispatchContract, type CapabilityTier, type WakeLevel } from "@oc/contract/agent-setup";
import "./device-setup.css";

const agentNames = { pi: "Pi", codex: "Codex", claude: "Claude", mcp: "通用 MCP", autopilot: "OC 自动驾驶" } as const;

const wakeLabel: Readonly<Record<WakeLevel, string>> = {
  resident: "OC 自动驾驶", events: "订阅 OC 事件", provider: "厂商消息接口", channel: "频道里提及", session: "会话内唤醒",
  heartbeat: "定时查看", human: "由你提醒",
};
/** Plain-language meaning per stable wake level id; the server text stays in the raw contract. */
const wakeMeaning: Readonly<Record<WakeLevel, string>> = {
  resident: "这台机器上的 OC 自动驾驶会自己领取并推进任务。",
  events: "Agent 的客户端订阅 OC 的事件，有任务时马上知道。",
  provider: "OC 通过 Agent 厂商的消息接口通知它。",
  channel: "在 Agent 所在的频道里提及它。",
  session: "Agent 在自己打开的会话里被唤醒。",
  heartbeat: "Agent 用自己的定时任务，每隔一段时间来看一次。",
  human: "OC 提醒你，由你告诉 Agent 去领取任务。",
};
const heartbeatMeaning: Readonly<Record<string, string>> = {
  frugal: "一天看几次，最省额度。", balanced: "工作时间里每隔几小时看一次。", prompt: "一小时看两次，最及时，也最耗额度。",
};
const tierLabel: Readonly<Record<CapabilityTier, string>> = { connected: "只连接", notified: "连接并接收提醒" };
const platformLabel: Readonly<Record<string, string>> = { linux: "Linux", macos: "macOS", windows: "Windows" };

function Brand() {
  return <a className="oc-device-setup__brand" href={ACCOUNT_HOME_PATH} aria-label={PRODUCT_NAME}><BrandMark /><span aria-hidden="true">{PRODUCT_NAME}</span></a>;
}

function StatePage({ tone, title, children, busy }: { readonly tone?: "error"; readonly title: string; readonly children?: ReactNode; readonly busy?: boolean }) {
  return <main className="oc-device-setup"><section className="oc-device-setup__state" role={tone === "error" ? "alert" : undefined} aria-busy={busy || undefined} data-tone={tone}>
    <BrandMark /><h1>{title}</h1>{children}
  </section></main>;
}

function DispatchDetails({ dispatch }: { readonly dispatch: AgentDispatchContract }) {
  return <details><summary>唤醒方式与查看频率</summary>
    <h3>唤醒方式（由强到弱）</h3>
    <ul>{dispatch.wake_levels.map((level) => <li key={level.id}><strong>{wakeLabel[level.id]}</strong>：{wakeMeaning[level.id]}</li>)}</ul>
    <h3>定时查看的频率</h3>
    <ul>{dispatch.heartbeat.choices.map((choice) => <li key={choice.id}><strong>每 {choice.minutes} 分钟{choice.minutes === dispatch.heartbeat.suggested_minutes ? "（建议）" : ""}</strong>：{heartbeatMeaning[choice.id] ?? choice.meaning}</li>)}</ul>
    <p>每次查看都会消耗这个 Agent 自己的额度，即使当时没有任务。</p>
    <h3>Agent 读到的原始步骤</h3>
    <ol lang="en">{dispatch.steps.map((step) => <li key={step}>{step}</li>)}</ol>
    <p lang="en">{dispatch.heartbeat.cost_notice}</p>
  </details>;
}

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
  const direct = contract?.direct_mcp;
  // For an Agent whose commands are not listed: one sentence that names the
  // two things connecting consists of, so nothing has to be discovered.
  const instruction = contract ? (direct
    ? `请把你自己接入我的 OC：把 ${direct.endpoint} 添加为名为 oc 的 MCP 服务（streamable-http），然后发起它的 MCP 登录，我会在浏览器里核对 OC 地址 ${contract.oc_origin} 和 oc:mcp 范围后同意一次。不需要 OC Client、WSL 或手工 Bearer token。连接成功后调用一次 work/claim/register-agent 登记你自己和你服务的项目。`
    : `请先读取 ${contract.contract_url} 的机器可读接入合同，并核对 OC 地址 ${contract.oc_origin}，按合同完成 MCP 接入与授权。`)
    + `${contract.entry_targets?.length ? "若你匹配合同里的 entry_targets，按其 default_install_tier 决定是否引导我另行授权通知 Adapter，connected 或 conditional 不得自行升级。" : ""}`
    + `${contract.dispatch ? "之后按合同 dispatch 段落选择你能做到的最强唤醒方式，创建定时任务或安装钩子前先问我，再在一个新会话里调用一次 next-task。" : ""}`
    + `不要索取或传递我的密码、登录凭据或供应商 secret；做不到的步骤如实告诉我。完整合同在 ${contract.contract_url} 。` : "";
  const copy = async () => {
    try { await navigator.clipboard.writeText(instruction); setCopied(true); setCopyFailure(""); }
    catch { setCopyFailure("浏览器未允许自动复制，请手动选择指令复制。"); }
  };
  // The optional command-line Client matters only when it was published and is broken.
  const optionalClientBroken = contract?.software.state === "unavailable";
  const directlyConnectable = Boolean(direct);
  return <main className="oc-device-setup oc-device-setup--instructions">
    <section className="oc-device-setup__sheet">
      <Brand />
      <header><h1>把 Agent 接入这个 OC</h1>
        <p>接入只有两样东西：一个 MCP 地址，和你在浏览器里同意一次。在 Agent 所在的机器上做就行，那台机器不需要安装 OC 应用。</p></header>
      {setup.isPending ? <p aria-busy="true">正在读取这个 OC 的接入信息…</p> : null}
      {setup.isError ? <div className="oc-device-setup__alert" role="alert"><p>安装合同暂不可用。请重试，或检查所选 OC 地址；不要根据文档猜测命令。</p><button type="button" onClick={() => void setup.refetch()}>重试安装合同</button></div> : null}
      {contract ? <>
        <p className="oc-device-setup__origin"><span>接入到</span><strong>{contract.oc_origin}</strong></p>
        {direct ? <section className="oc-device-setup__commands" aria-label="直接连接的命令">
          {direct.clients.map((client) => <article key={client.id} data-agent={client.id}>
            <h2>{client.label}</h2>
            <pre><code>{client.add_command}{"\n"}{client.login_command}</code></pre>
          </article>)}
        </section> : null}
        {optionalClientBroken ? <div className="oc-device-setup__alert" role="status"><p>可选的 OC 命令行入口暂不可用：{contract.software.reason}{directlyConnectable ? " 这不影响上面的直接连接。" : " 当前不能执行安装，请稍后重试。"}</p></div> : null}
        <div className="oc-device-setup__instruction">
          <p>其他支持 MCP 的 Agent：把这段话发给它。</p>
          <blockquote tabIndex={0} aria-label="给 Agent 的指令">{instruction}</blockquote>
          <div><button type="button" data-copied={copied || undefined} onClick={() => void copy()}>{copied ? "已复制指令" : "复制给 Agent 的指令"}</button>
            <span role="status">{copied ? "现在粘贴到 Agent 的对话里。" : ""}</span></div>
          {copyFailure ? <p className="oc-device-setup__error" role="alert">{copyFailure}</p> : null}
        </div>
        <ol className="oc-device-setup__steps">
          <li><h2>接入</h2><p>{contract.direct_mcp ? "Agent 客户端会打开当前 OC 的 OAuth 页面。核对 Agent 名称、OC 地址和 oc:mcp 范围后点「允许」；不复制 token。你同意之后，它立刻出现在 OC 的「Agent 与连接」里。" : "Agent 会给你一个链接。在浏览器里核对机器和 Agent 后点「允许连接」，再把一次性验证码交回给它。"}授权范围：{contract.consent.mcp.scope}。</p></li>
          <li><h2>登记</h2><p>Agent 调用一次 register-agent，告诉 OC 它是哪一种 Agent、服务哪些项目。没登记也能用，只是 OC 不知道它多久会来查看一次。</p></li>
          {contract.dispatch ? <>
            <li><h2>选择唤醒方式</h2><p>Agent 会选它能做到的最及时的方式；创建定时任务前会先问你。它多快能领到任务，取决于这一步。</p></li>
            <li><h2>领取第一个任务</h2><p>接入完成后，Agent 在一个新会话里领取一次任务。之后有就绪的任务，它会自己来领。</p></li>
          </> : null}
        </ol>
        <p className="oc-device-setup__note">OC 不会在你的机器上启动、托管或接管任何 Agent 会话，也不会接触你的登录凭据。登录、加入成员和授权 Agent 彼此独立。</p>
        <div className="oc-device-setup__more">
          {contract.dispatch ? <DispatchDetails dispatch={contract.dispatch} /> : null}
          {contract.platforms.length ? <details><summary>可选：不支持 MCP OAuth 的 Agent 使用的命令行入口</summary>
            {contract.platforms.map((platform) => <section key={platform.platform}><h3>{platformLabel[platform.platform] ?? platform.platform}</h3>
              <ul>{platform.requirements.map((item) => <li key={item}>{item}</li>)}</ul>
              <pre><code>{platform.bootstrap_command}</code></pre>
              <pre><code>{platform.enrollment_command}</code></pre>
              <a href={platform.readme_url}>安装说明</a>
            </section>)}
          </details> : null}
          <details><summary>能力边界与已知限制</summary>
            <p>接入生效可能需要新建一个 Agent 会话。接入成功，不等于 Agent 自己客户端里的新对话会自动出现在 OC。</p>
            {contract.entry_targets?.length ? <ul>{contract.entry_targets.map((target) => <li key={target.id}>{target.label}：默认{tierLabel[target.default_install_tier]}；{target.notification.state === "supported" ? "可接收 OC 的提醒" : target.notification.state === "conditional" ? "满足条件时可接收 OC 的提醒" : "不支持接收提醒"}{target.wake ? `；默认唤醒方式为${wakeLabel[target.wake.default]}` : ""}。</li>)}</ul> : null}
            <ul>{contract.agents.map((agent) => <li key={agent.name}>{agent.label}：支持接入；{agent.wake ? `可用唤醒方式：${agent.wake.levels.map((level) => wakeLabel[level]).join("、")}${agent.wake.verified ? "" : "（尚未实测）"}；` : ""}原生日常会话自动捕获{agent.native_daily_sessions === "unsupported" ? "不支持" : "未验证"}。</li>)}</ul>
            <ul>{contract.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
            <p>没有图形界面的 Linux 机器使用同一份接入合同；不提供 Linux 桌面版下载。</p>
          </details>
        </div>
        <footer><a href={contract.contract_url}>机器可读安装合同（JSON）</a>
          {officialOrigin ? <><a href={`${officialOrigin}/#linux-headless`}>在 Linux 服务器上部署 OC</a><a href={`${officialOrigin}/#downloads`}>下载桌面版</a></> : null}</footer>
      </> : null}
    </section>
  </main>;
}

function ConnectionLogin() {
  const returnTo = `${window.location.pathname}${window.location.search}`;
  const loginUrl = admissionApi.loginUrl(returnTo);
  return <main className="oc-device-setup">
    <section className="oc-device-setup__sheet">
      <Brand />
      <header><h1>登录并继续</h1>
        <p>有一个 Agent 请求连接你的 OC。请先用你登录 {PRODUCT_NAME} 的同一个 Google 账号或邮箱登录；Agent 不会接触你的登录凭据。</p></header>
      <a className="oc-device-setup__primary" href={loginUrl}>登录并继续</a>
    </section>
  </main>;
}

function Approval({ requestCode }: { readonly requestCode: string }) {
  const [authorizationCode, setAuthorizationCode] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [declined, setDeclined] = useState(false);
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

  if (request.isPending) return <StatePage title="正在读取连接请求…" busy />;
  if (request.isError || !detail) return <StatePage tone="error" title="连接链接已失效"><p>请求可能已过期或已被使用。回到 Agent，让它重新执行 OC 接入即可。</p></StatePage>;
  if (declined) return <StatePage title="没有允许这次连接"><p>这台机器没有获得任何访问权限，请求会自动过期。如果不是你发起的，可以直接关闭本页。</p>
    <button type="button" className="oc-device-setup__quiet" onClick={() => setDeclined(false)}>重新查看请求</button></StatePage>;

  const expires = new Date(detail.expires_at);
  const autopilot = detail.agent === "autopilot";
  return <main className="oc-device-setup">
    <section className="oc-device-setup__sheet">
      <Brand />
      {authorizationCode ? <>
        <header><p className="oc-device-setup__badge">连接已允许</p><h1>复制一次性验证码</h1>
          <p>把下面的验证码粘贴回刚才的 Agent。验证码只能使用一次。</p></header>
        <code className="oc-device-setup__code" aria-live="polite">{authorizationCode}</code>
        <button type="button" className="oc-device-setup__primary" onClick={() => void copy()}>{copied ? "已复制" : "复制验证码"}</button>
        <p className="oc-device-setup__note">粘贴后可以关闭本页，Agent 会继续完成安装和连接。</p>
      </> : <>
        <header><h1>允许连接这台机器？</h1>
          <p>确认这是你刚刚在 Agent 中发起的连接，并且请求码与 Agent 显示的一致。</p></header>
        <dl>
          <div><dt>机器</dt><dd>{detail.machine_label}</dd></div>
          <div><dt>Agent</dt><dd>{agentNames[detail.agent]}</dd></div>
          <div><dt>请求码</dt><dd><code>{detail.user_code}</code></dd></div>
        </dl>
        <ul className="oc-device-setup__grants" aria-label="允许后">
          {autopilot ? <>
            <li>这台机器上的 OC 自动驾驶会在你选定的文件夹里自动执行任务。</li>
            <li>它能做什么，只由那台机器上的设置决定。</li>
          </> : <>
            <li>只授权这台机器和当前 Agent。</li>
            <li>其他 Agent、项目和已有对话不会被接管。</li>
          </>}
          <li>Agent 不会接触你的登录凭据。</li>
        </ul>
        <div className="oc-device-setup__actions">
          <button type="button" className="oc-device-setup__primary" onClick={() => void approve()} disabled={busy}>{busy ? "正在允许…" : detail.state === "approved" ? "重新生成验证码" : "允许连接"}</button>
          <button type="button" className="oc-device-setup__quiet" onClick={() => setDeclined(true)} disabled={busy}>不是我发起的</button>
        </div>
        {Number.isNaN(expires.valueOf()) ? null : <p className="oc-device-setup__expiry">请求在 <time dateTime={detail.expires_at}>{expires.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}</time> 前有效。</p>}
      </>}
      {failure ? <p className="oc-device-setup__error" role="alert">{failure}</p> : null}
    </section>
  </main>;
}

function DeviceApprovalApplication({ requestCode }: { readonly requestCode: string }) {
  const principal = useQuery({ queryKey: ["probe", "principal"], queryFn: ({ signal }) => probeApi.principal(signal) });
  if (!requestCode) return <StatePage tone="error" title="连接链接不完整"><p>请使用 Agent 给出的完整链接。</p></StatePage>;
  if (principal.isPending) return <StatePage title="正在确认登录…" busy />;
  if (principal.isError) return <StatePage tone="error" title="暂时无法连接 OC"><p>检查网络后重试。</p><button type="button" className="oc-device-setup__primary" onClick={() => void principal.refetch()}>重试</button></StatePage>;
  if (principal.data.login_required && !principal.data.authed) return <ConnectionLogin />;
  return <Approval requestCode={requestCode} />;
}

export function DeviceSetupApplication() {
  const requestCode = requestFromLocation();
  useEffect(() => { document.title = window.location.pathname === "/setup" ? "接入 Agent · OC" : "允许连接 · OC"; }, []);
  if (!requestCode && window.location.pathname === "/setup") return <SetupInstructions />;
  return <DeviceApprovalApplication requestCode={requestCode} />;
}
