import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { operationHost, type AuthState, type ConnectionState, type NativeHost, type RuntimeResult, type ServerCompatibility, type UpdateState } from "../native";
import { currentOperationId } from "@/platform/diagnostics";
import { BrandMark, Dialog } from "@/ui/primitives";
import { navigateClient } from "../router";
import { useConnectionState } from "@/query/connection-state";
import "./connection.css";

/**
 * The client's own first screen.
 *
 * A person who opens OC for the first time is guided through three steps:
 *
 * 1. 登录 — the official account is opened in the system browser, so every later
 *    confirmation reuses that browser session.
 * 2. 启动或连接 — exactly two choices: run OC on this computer, or connect to an
 *    OC that already runs elsewhere. The confirmations that follow (this OC is
 *    yours; this computer may sign in) are opened one after the other without
 *    further clicks.
 * 3. 连接第一个 Agent — one sentence to hand to any Agent. As soon as an Agent
 *    is connected the client opens the Workspace on Agent › 连接.
 *
 * Someone who has finished this before sees the same screen as plain connection
 * settings; management, uninstall preparation and diagnostics stay below.
 */

const PHASE_NAMES: Record<string, string> = {
  unconfigured: "尚未开始", ready: "运行中", offline: "正在启动", stopped: "已停止",
  "authorization-required": "待确认身份", error: "需要处理",
};

const AUTH_ERRORS: Record<string, string> = {
  keychain_unavailable: "系统钥匙串不可用，无法安全保存登录状态。",
};

type TerminalAgent = "claude-code" | "codex";
type Stage = "checking" | "signin" | "choose" | "finish" | "agent" | "settings";

/** Where the private-cloud installation is explained (the official site). */
const OFFICIAL_SITE = "https://oc.enjoyapier.cloud";
/** The Workspace view a newly connected Agent appears in. */
const AGENT_CONNECTIONS_PATH = "/cockpit?v=agent&agent_view=connections";
/** Agents known to connect over MCP; any other MCP-capable Agent works the same way. */
const SUPPORTED_AGENTS = [
  "Claude Code", "Codex", "Cursor", "OpenCode", "Qwen Code", "Kimi", "Kiro", "Goose", "Antigravity", "Pi", "GitHub Copilot",
] as const;
const STEPS = ["登录", "启动或连接", "连接 Agent"] as const;
const SIGNED_IN_KEY = "oc.client.first-run.signed-in";
const ONBOARDED_KEY = "oc.client.first-run.done";
const OWNER_POLL_MS = 5000;
const LEAVE_MS = 700;

interface Feedback { readonly message: string; readonly error: boolean }

/** Per-installation conveniences only; the screen works when storage is unavailable. */
function remembered(key: string): boolean {
  try { return window.localStorage.getItem(key) === "1"; } catch { return false; }
}
function remember(key: string): void {
  try { window.localStorage.setItem(key, "1"); } catch { /* the flow still works for this visit */ }
}
function forget(key: string): void {
  try { window.localStorage.removeItem(key); } catch { /* nothing was remembered */ }
}

function stateOf(result: RuntimeResult | ConnectionState | null | undefined): ConnectionState | null {
  if (!result) return null;
  const candidate = (result as RuntimeResult).state ?? result;
  return candidate && typeof candidate === "object" && "phase" in candidate ? candidate as ConnectionState : null;
}

function doctorProblem(result: RuntimeResult | null): string | null {
  if (!result || result.doctor?.host_ready !== false) return null;
  const failures = (result.doctor.checks ?? []).filter((check) => check.status === "fail")
    .map((check) => `${check.summary}${check.remediation ? `\n${check.remediation}` : ""}`);
  return failures.join("\n") || "这台电脑暂时不满足运行 OC 的条件。";
}

/** The one sentence a person hands to any Agent; the Agent reads the guide and connects itself. */
function agentSentence(mcpUrl: string, guideUrl: string): string {
  return `请把你自己接入我的 OC：${mcpUrl} 。接入指引在 ${guideUrl} ，请先说明会做哪些改动，经我确认后再执行。`;
}

/** Terminal commands for the Agents that have one; kept out of the main path. */
function terminalCommand(kind: TerminalAgent, mcpUrl: string) {
  if (kind === "claude-code") {
    return {
      intro: "在终端里运行下面这一行，然后在 Claude Code 里输入 /mcp，按提示在浏览器中授权即可。",
      command: `claude mcp add --transport http oc ${mcpUrl}`,
    };
  }
  return {
    intro: "在终端里依次运行下面两行；第二行会打开浏览器完成授权。",
    command: `codex mcp add oc --url ${mcpUrl}\ncodex mcp login oc`,
  };
}

function StepIndicator({ current, compact = false }: { current: number; compact?: boolean }) {
  return <ol className="oc-connection__steps" data-compact={compact || undefined} aria-label="开始使用的三个步骤">
    {STEPS.map((label, index) => <li key={label} data-state={index < current ? "done" : index === current ? "current" : "todo"}
      aria-current={index === current ? "step" : undefined}>
      <i aria-hidden="true">{index < current ? "✓" : index + 1}</i><span>{label}</span>
    </li>)}
  </ol>;
}

export function ConnectionApplication({ host }: { host: NativeHost }) {
  const { live } = useConnectionState();
  const query = new URLSearchParams(window.location.search);
  const prefilledEndpoint = query.get("endpoint") ?? "";
  const showUpdatesByDefault = query.get("updates") === "1";
  const autoEnter = useRef(query.get("auto") === "1");
  const [state, setState] = useState<ConnectionState | null>(null);
  const [diagnostics, setDiagnostics] = useState("尚未读取");
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [compatibility, setCompatibility] = useState<ServerCompatibility | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [showJoin, setShowJoin] = useState(Boolean(prefilledEndpoint));
  const [terminalAgent, setTerminalAgent] = useState<TerminalAgent>("claude-code");
  const [copyNote, setCopyNote] = useState("");
  /** `null` until the first answer, so "no Agent yet" is never assumed. */
  const [connectedAgents, setConnectedAgents] = useState<number | null>(null);
  const [acknowledged, setAcknowledged] = useState(() => remembered(SIGNED_IN_KEY));
  const [onboarded, setOnboarded] = useState(() => remembered(ONBOARDED_KEY));
  const [accountOpened, setAccountOpened] = useState(false);
  const [accountNote, setAccountNote] = useState("");
  const [confirmAction, setConfirmAction] = useState<"stop" | "signout" | "disconnect" | null>(null);
  const [choice, setChoice] = useState<"local" | "remote" | null>(null);
  const [leaving, setLeaving] = useState(false);
  const busyRef = useRef(false);
  /** True once the person chose 本地启动 or 远程连接 in this visit: the confirmations then follow on their own. */
  const [chained, setChained] = useState(false);
  const ownerOpened = useRef(false);
  const signInStarted = useRef(false);
  const flowOperation = useRef<string | null>(null);
  /** True once this visit has seen the OC without any Agent, so a later Agent is the first one. */
  const sawNoAgent = useRef(false);

  const render = useCallback((result: RuntimeResult) => {
    const next = stateOf(result);
    if (next) setState(next);
    setDiagnostics(JSON.stringify(result, null, 2));
  }, []);

  /** Run one host operation; progress and errors are reported in plain words. */
  const operation = useCallback(async (label: string, task: () => Promise<RuntimeResult | null | void>,
    { quiet = false, background = false }: { quiet?: boolean; background?: boolean } = {}) => {
    if (busyRef.current) return null;
    const connection = operationHost(host);
    busyRef.current = true;
    // A background re-check neither disables the controls nor reports a passing failure.
    if (!background) setBusy(true);
    if (!quiet) setFeedback({ message: `${label}…`, error: false });
    try {
      const result = await task();
      if (result) render(result);
      const problem = doctorProblem(result ?? null);
      if (problem) setFeedback({ message: problem, error: true });
      else if (!quiet) setFeedback(null);
      return result ?? null;
    } catch (error) {
      if (background) return null;
      let message = error instanceof Error ? error.message : "操作没有完成，请重试。";
      try { render(await connection.server.invoke("status")); }
      catch { message += "\n暂时无法读取 OC 的状态。"; }
      setFeedback({ message, error: true });
      return null;
    } finally {
      busyRef.current = false;
      if (!background) setBusy(false);
    }
  }, [host, render]);

  const refreshAccess = useCallback(async (connection = host) => {
    const [authState, compatible] = await Promise.all([
      connection.auth.status().catch(() => null),
      connection.server.compatibility().catch(() => null),
    ]);
    setAuth(authState);
    setCompatibility(compatible);
  }, [host]);

  useEffect(() => {
    const offState = host.server.onState((next) => { setState(next); void refreshAccess(); });
    const offAuth = host.auth.onChange((next) => { setAuth(next); void refreshAccess(); });
    void (async () => {
      const result = await operation("正在读取 OC 状态", () => host.server.invoke("status"), { quiet: true });
      const current = stateOf(result);
      // A deliberate Stop is reported as ``stopped``; an installer replacement
      // can terminate the owned process tree before the replacement Client
      // starts, which is reported as ``offline``. Both retain the same local
      // Instance and should resume on application launch.
      if (current?.mode === "create" && (current.phase === "stopped" || current.phase === "offline") && current.local?.installed) {
        await operation("正在启动你的 OC", () => host.server.invoke("start"));
      }
      await refreshAccess();
    })();
    return () => { offState(); offAuth(); };
  }, [host, operation, refreshAccess]);

  const configured = Boolean(state?.mode);
  const local = state?.mode === "create";
  const reachable = state?.phase === "ready";
  const signedIn = auth?.phase === "signed_in";
  const workspaceReady = configured && reachable && signedIn && compatibility?.compatible === true;
  const ownerPending = local && state?.phase === "authorization-required";
  const verificationUrl = ownerPending ? state?.authorization?.verificationUrl ?? null : null;
  const endpoint = state?.endpoint ?? null;
  const guideUrl = endpoint ? `${endpoint}/setup` : "";
  const mcpUrl = endpoint ? `${endpoint}/mcp` : "";
  const sentence = endpoint ? agentSentence(mcpUrl, guideUrl) : "";
  const terminal = endpoint ? terminalCommand(terminalAgent, mcpUrl) : null;
  const stage: Stage = !state ? "checking"
    : !configured ? (acknowledged || prefilledEndpoint ? "choose" : "signin")
      : !workspaceReady ? "finish"
        : onboarded ? "settings"
          : connectedAgents === null ? "checking" : "agent";

  const finishOnboarding = useCallback(() => { remember(ONBOARDED_KEY); setOnboarded(true); }, []);
  const enterWorkspace = () => { finishOnboarding(); navigateClient("/cockpit"); };

  useEffect(() => {
    // An Agent that completed MCP authorization (or a classic enrollment)
    // holds an Agent credential of this Account: show it as connected.
    if (!signedIn || !reachable) return;
    let stopped = false;
    const check = async () => {
      try {
        const response = await host.api.request({ path: "/v1/account/hands" });
        if (response.status !== 200) { if (!stopped) setConnectedAgents((value) => value ?? 0); return; }
        const hands = (JSON.parse(response.body)?.hands ?? []) as { kind?: string; revoked?: boolean }[];
        const count = hands.filter((row) => (row.kind === "oauth_mcp" || row.kind === "hand") && !row.revoked).length;
        if (!stopped) setConnectedAgents(count);
      } catch { if (!stopped) setConnectedAgents((value) => value ?? 0); }
    };
    void check();
    const off = host.resourceChanges?.observe((notice) => {
      if (notice.type === "reset" || (notice.type === "change" && ["account", "work", "system"].includes(notice.change.resource))) void check();
    });
    const timer = live === "live" ? null : window.setInterval(() => { void check(); }, 5000);
    return () => { stopped = true; off?.(); if (timer !== null) window.clearInterval(timer); };
  }, [host, signedIn, reachable, live]);

  useEffect(() => {
    // At application start, go straight to the Workspace when this computer is
    // already connected, signed in and compatible with the server.
    if (autoEnter.current && workspaceReady) { autoEnter.current = false; remember(ONBOARDED_KEY); navigateClient("/cockpit"); }
    else if (autoEnter.current && state && auth && compatibility) autoEnter.current = false;
  }, [workspaceReady, state, auth, compatibility]);

  useEffect(() => {
    // The first Agent has arrived: settle into the Workspace on Agent › 连接.
    if (!workspaceReady || onboarded || connectedAgents === null) return;
    if (connectedAgents === 0) { sawNoAgent.current = true; return; }
    if (!sawNoAgent.current) { finishOnboarding(); return; }
    remember(ONBOARDED_KEY);
    setLeaving(true);
    const timer = window.setTimeout(() => { navigateClient(AGENT_CONNECTIONS_PATH); }, LEAVE_MS);
    return () => window.clearTimeout(timer);
  }, [workspaceReady, onboarded, connectedAgents, finishOnboarding]);

  async function openOfficialSignIn() {
    setAccountNote("");
    try {
      await host.openAccount();
      setAccountNote("已在浏览器中打开登录页。登录完成后回到这里继续。");
    } catch (error) {
      setAccountNote(`${error instanceof Error ? error.message : "暂时打不开登录页。"}\n可以先继续，稍后在「账户与套餐」里登录。`);
    }
    setAccountOpened(true);
  }

  function continueAfterSignIn() { remember(SIGNED_IN_KEY); setAcknowledged(true); }

  async function start() {
    flowOperation.current = currentOperationId();
    const connection = operationHost(host, flowOperation.current);
    // Choosing 本地启动 is the person's consent to run OC on this computer.
    setChoice("local");
    ownerOpened.current = false; signInStarted.current = false;
    const checked = await operation("正在检查这台电脑", () => connection.server.invoke("doctor"));
    if (!checked || checked.doctor?.host_ready !== true) { setChoice(null); return; }
    setChained(true);
    const created = await operation("正在准备你的 OC，首次大约需要一两分钟", () => connection.server.invoke("create", { confirmed: true }));
    if (!stateOf(created)?.mode) { setChained(false); setChoice(null); }
    await refreshAccess(connection);
  }

  const confirmOwner = useCallback(async ({ quiet = false }: { quiet?: boolean } = {}) => {
    const connection = operationHost(host, currentOperationId() ?? flowOperation.current);
    const result = await operation("正在打开身份确认页面", () => connection.server.invoke("owner-continue", { confirmed: true }), { quiet, background: quiet });
    const next = stateOf(result);
    const url = next?.phase === "authorization-required" ? next.authorization?.verificationUrl : null;
    if (url && !(quiet && ownerOpened.current)) {
      ownerOpened.current = true;
      await connection.openExternal(url);
      setFeedback({ message: "已在浏览器中打开确认页面。确认后这里会自动继续。", error: false });
    }
    if (next && next.phase !== "authorization-required") await refreshAccess(connection);
  }, [host, operation, refreshAccess]);

  const signIn = useCallback(async () => {
    const connection = operationHost(host, currentOperationId() ?? flowOperation.current);
    setFeedback({ message: "已在浏览器中打开登录页；完成后会自动回到这里。", error: false });
    try {
      const next = await connection.auth.signIn();
      setAuth(next);
      await refreshAccess(connection);
      setFeedback(null);
    } catch (error) {
      setFeedback({ message: error instanceof Error ? error.message : "登录没有完成，请重试。", error: true });
      await refreshAccess(connection);
    }
  }, [host, refreshAccess]);

  useEffect(() => {
    // After the person's own choice, the confirmation that this OC is theirs
    // opens by itself and is re-checked until it has been accepted.
    if (!chained || !ownerPending || busy) return;
    if (!ownerOpened.current) void confirmOwner();
    const timer = window.setInterval(() => { void confirmOwner({ quiet: true }); }, OWNER_POLL_MS);
    return () => window.clearInterval(timer);
  }, [chained, ownerPending, confirmOwner, busy]);

  useEffect(() => {
    // ...followed by this computer's sign-in, which reuses the same browser session.
    if (!chained || signInStarted.current) return;
    if (!configured || !reachable || ownerPending || !auth || auth.phase !== "signed_out") return;
    if (compatibility && !compatibility.compatible) return;
    signInStarted.current = true;
    void signIn();
  }, [chained, configured, reachable, ownerPending, auth, compatibility, signIn]);

  async function submitJoin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    flowOperation.current = currentOperationId();
    const connection = operationHost(host, flowOperation.current);
    const target = String(new FormData(event.currentTarget).get("endpoint") ?? "").trim();
    setChoice("remote");
    ownerOpened.current = false; signInStarted.current = false;
    setChained(true);
    const joined = await operation("正在连接", () => connection.server.invoke("connect-view", { endpoint: target, confirmed: true }));
    if (!stateOf(joined)?.mode) { setChained(false); setChoice(null); }
    await refreshAccess(connection);
  }

  function skipAgent() { finishOnboarding(); navigateClient("/cockpit"); }

  function copy(text: string, done: string) {
    void navigator.clipboard.writeText(text).then(() => setCopyNote(done), () => setCopyNote("复制被阻止了，请手动选择上面的文字复制。"));
  }

  const agentPanel = endpoint ? <section className="agent-instructions" aria-labelledby="agent-title">
    <h2 id="agent-title">{stage === "agent" ? "把这句话发给你的 Agent" : "连接 Agent"}</h2>
    {(connectedAgents ?? 0) > 0 ? <p id="agent-connected" className="oc-connection__success" role="status">✓ 已有 Agent 连接到这个 OC。</p> : null}
    <p>每一种 Agent 都用同一句话。Agent 会按指引自己完成连接，过程中需要你在浏览器里同意一次。</p>
    <pre id="agent-prompt">{sentence}</pre>
    <div className="actions">
      <button id="copy-agent-prompt" type="button" onClick={() => copy(sentence, "已复制，去发给你的 Agent 吧。")}>复制这句话</button>
      <button className="quiet" type="button" onClick={() => { void host.openExternal(guideUrl); }}>查看完整接入说明</button>
    </div>
    <p role="status" aria-live="polite">{copyNote}</p>
    <div className="oc-connection__agents" aria-label="支持的 Agent">
      <span>支持</span>
      <ul>{SUPPORTED_AGENTS.map((name) => <li key={name}><i aria-hidden="true">{name.slice(0, 1)}</i>{name}</li>)}
        <li data-more>以及其他支持 MCP 的 Agent</li></ul>
    </div>
    <details id="agent-terminal"><summary>用终端命令连接 Claude Code 或 Codex</summary>
      <div className="choices" role="group" aria-label="选择你使用的 Agent">
        {([["claude-code", "Claude Code"], ["codex", "Codex"]] as const).map(([kind, name]) =>
          <button key={kind} id={`agent-${kind}`} className="choice" type="button" aria-pressed={terminalAgent === kind} onClick={() => { setTerminalAgent(kind); setCopyNote(""); }}>
            <strong>{name}</strong>
          </button>)}
      </div>
      <p>{terminal?.intro}</p>
      <pre id="agent-command">{terminal?.command}</pre>
      <div className="actions">
        <button className="secondary" type="button" onClick={() => copy(terminal?.command ?? "", "命令已复制。")}>复制命令</button>
      </div>
    </details>
    {local ? <p className="oc-connection__note">这台电脑上的 OC 只接受这台电脑上的应用和 Agent 连接。要用手机、其他电脑或运行在云端的 Agent 访问，请把 OC 安装到你自己的云服务器上；这台电脑上的数据可以备份后恢复到服务器。<button className="quiet" type="button" onClick={() => { void host.openExternal(`${OFFICIAL_SITE}/#linux-headless`); }}>查看服务器安装方法</button></p> : null}
  </section> : null;

  const accessSteps = <>
    {ownerPending ? <section id="authorization-step" className="step">
      <h2>确认这是你的 OC</h2>
      <p>在浏览器中用你的 OC 账户确认一次，以后就不需要再做这一步。{chained ? "确认后这里会自动继续。" : ""}</p>
      <div className="actions">
        <button id="owner-continue" type="button" disabled={busy} onClick={() => { void confirmOwner(); }}>{verificationUrl ? "我已确认" : "在浏览器中确认"}</button>
        {verificationUrl ? <button className="quiet" type="button" disabled={busy} onClick={() => { void host.openExternal(verificationUrl); }}>重新打开确认页面</button> : null}
      </div>
    </section> : null}
    <section className="step" aria-label="这台电脑的登录">
      <h2>登录这台电脑</h2>
      {signedIn ? <p>已登录{auth?.account ? `：${auth.account}` : ""}。</p>
        : auth?.phase === "waiting" ? <p>已在浏览器中打开登录页；完成后会自动回到这里。</p>
          : <p>在浏览器里同意这台电脑使用你的账户。浏览器里已经登录的话，只需要点一次同意；登录状态只保存在这台电脑上。</p>}
      {auth?.error ? <p className="oc-connection__error">{AUTH_ERRORS[auth.error] ?? auth.error}</p> : null}
      {compatibility && !compatibility.compatible ? <p className="oc-connection__error">
        {compatibility.reason === "unsupported_api_contract" ? "这个 OC 的版本与当前应用不匹配，请把两边都更新到最新版本。" : "暂时无法确认 OC 的版本，请稍后重试。"}
      </p> : null}
      <div className="actions">
        {!signedIn ? <button id="sign-in" type="button" disabled={busy || !reachable || ownerPending || auth?.phase === "waiting"} onClick={() => { void signIn(); }}>登录</button> : null}
        {auth?.phase === "waiting" ? <button className="quiet" type="button" onClick={() => { void host.auth.cancel().then(setAuth); }}>取消登录</button> : null}
      </div>
    </section>
  </>;

  const management = configured ? <details className="step" id="management"><summary>管理</summary>
    <div className="actions">
      {local ? <button className="secondary" type="button" disabled={busy} onClick={() => { void operation("正在启动 OC", () => host.server.invoke("start")); }}>启动 OC</button> : null}
      {local ? <button className="quiet" type="button" disabled={busy}
        onClick={() => setConfirmAction("stop")}>停止 OC</button> : null}
      <button className="quiet" type="button" onClick={() => { void host.openAccount(); }}>账户与套餐</button>
      {signedIn ? <button className="quiet" type="button" disabled={busy}
        onClick={() => setConfirmAction("signout")}>退出登录</button> : null}
      <button id="disconnect" className="quiet" type="button" disabled={busy}
        onClick={() => setConfirmAction("disconnect")}>断开</button>
    </div>
    <details><summary>卸载应用前</summary>
      <p>准备卸载只会清理这个应用的连接设置，你的项目数据始终保留。</p>
      <UninstallControl busy={busy} onPrepare={async (confirmed) => {
        const result = await operation("正在准备卸载", () => host.server.invoke("prepare-uninstall", { confirmed }));
        if (result?.safeToUninstall) { forget(ONBOARDED_KEY); forget(SIGNED_IN_KEY); }
        if (result?.safeToUninstall) setFeedback({ message: "已准备好卸载，数据已保留。现在可以关闭 OC 并在系统设置中移除这个应用。", error: false });
      }} />
    </details>
  </details> : null;

  return <div className="oc-connection" data-platform={host.platform} data-stage={stage} data-leaving={leaving || undefined}>
    <header className="oc-connection__header" data-connection-header>
      <button className="oc-connection__brand" type="button" aria-label="应用菜单" onClick={() => { void host.openMenu(); }}>
        <BrandMark className="oc-connection__mark" />
        <strong>OC</strong>
      </button>
      <span className="oc-connection__promise" />
      <span className="oc-connection__summary">
        <span id="role-label">{local ? "在这台电脑上运行" : state?.mode === "join" ? "已连接其他电脑上的 OC" : "欢迎"}</span>
        <small id="connection-location" title={endpoint ?? ""}>{state?.mode === "join" ? endpoint : signedIn && auth?.account ? auth.account : ""}</small>
      </span>
      <span id="phase" className="oc-connection__badge" data-phase={state?.phase ?? "checking"}>{PHASE_NAMES[state?.phase ?? ""] ?? "正在检查"}</span>
    </header>
    <main className="oc-connection__main">
      {stage === "signin" || stage === "choose" ? <StepIndicator current={stage === "signin" ? 0 : 1} compact={stage === "choose" && !showJoin} /> : null}
      {stage === "finish" && chained ? <StepIndicator current={1} /> : null}
      {stage === "agent" ? <StepIndicator current={2} /> : null}

      {feedback ? <div id="feedback" className="oc-connection__feedback" role="status" aria-live="polite" data-error={feedback.error}>
        {feedback.message}
        {feedback.error ? <div className="actions">
          <button className="quiet" type="button" disabled={busy} onClick={() => { const connection = operationHost(host); void operation("正在重新检查", () => connection.server.invoke(configured ? "status" : "doctor")).then(() => refreshAccess(connection)); }}>重试</button>
          <button className="quiet" type="button" onClick={() => copy(diagnostics, "诊断信息已复制，可以发给我们的支持人员。")}>复制诊断信息</button>
        </div> : null}
      </div> : null}

      {stage === "signin" ? <section aria-label="登录">
        <h1>先登录你的 OC 账户</h1>
        <p>OC 是你自己的空间：看清并长期保存你和你的 Agent 手里有什么。</p>
        <p>登录在浏览器里完成，用的就是官网的账户。账户只用来确认身份和会员；你的项目、资料和 Agent 留下的内容，都保存在你自己的电脑或服务器上，不会上传给我们。</p>
        <div className="actions">
          {!accountOpened
            ? <button id="official-sign-in" data-diagnostic-action="登录" className="oc-connection__primary" type="button" onClick={() => { void openOfficialSignIn(); }}>登录</button>
            : <>
              <button id="sign-in-continue" className="oc-connection__primary" type="button" onClick={continueAfterSignIn}>我已登录，继续</button>
              <button className="quiet" type="button" onClick={() => { void openOfficialSignIn(); }}>重新打开登录页</button>
            </>}
        </div>
        <p id="official-sign-in-note" role="status" aria-live="polite">{accountNote}</p>
      </section> : null}

      {stage === "choose" && !showJoin ? <section className="oc-connection__choose" aria-labelledby="choose-title">
        <h1 id="choose-title" className="oc-visually-hidden">在这台电脑上启动 OC，还是连接到已有的 OC</h1>
        <div className="oc-connection__ripples" data-chosen={choice ?? undefined}>
          <button id="create-submit" className="oc-connection__ripple" type="button" disabled={busy} data-chosen={choice === "local" || undefined}
            onClick={() => { void start(); }}>
            <strong>本地启动</strong><span>在这台电脑上运行</span>
          </button>
          <button id="choose-join" className="oc-connection__ripple" type="button" disabled={busy}
            onClick={() => setShowJoin(true)}>
            <strong>远程连接</strong><span>连接到已有的 OC</span>
          </button>
        </div>
      </section> : null}

      {stage === "choose" && showJoin ? <section aria-label="远程连接">
        <form onSubmit={(event) => { void submitJoin(event); }}>
          <h2>连接到已有的 OC</h2>
          <label>OC 地址<input id="endpoint" name="endpoint" type="url" required placeholder="https://oc.example.com" autoComplete="url" spellCheck={false} defaultValue={prefilledEndpoint} /></label>
          <p>粘贴那台电脑或服务器上 OC 的地址即可，不需要密码。连接后会在浏览器里让你同意这台电脑登录。</p>
          <div className="actions">
            <button type="submit" data-diagnostic-action="连接" disabled={busy}>连接</button>
            <button className="quiet" type="button" disabled={busy} onClick={() => setShowJoin(false)}>返回</button>
          </div>
        </form>
      </section> : null}

      {stage === "finish" ? <section>
        <h1>{chained ? "在浏览器里确认一下" : local ? "你的 OC 已在这台电脑上运行。" : "已连接到你的 OC。"}</h1>
        {chained ? <p>{local ? "OC 已经在这台电脑上运行。" : "已经连接上了。"}浏览器会自动打开，你只需要在里面点同意；完成后这里会自己继续。</p> : null}
        {accessSteps}
        {!chained ? agentPanel : null}
        {!chained ? <div className="actions">
          <button id="enter-workspace" type="button" disabled>进入工作区</button>
        </div> : null}
      </section> : null}

      {stage === "agent" ? <section>
        <h1>{leaving ? "Agent 已连接。" : "连接你的第一个 Agent"}</h1>
        <p>{leaving ? "正在打开你的空间…" : "连上以后，Agent 做过的工作和留下的资料就会出现在这里，由你长期保存。"}</p>
        {agentPanel}
        {!leaving ? <div className="actions oc-connection__waiting">
          <span role="status"><i aria-hidden="true" />正在等待 Agent 连接…</span>
          <button id="skip-agent" className="quiet" type="button" onClick={skipAgent}>稍后再连</button>
        </div> : null}
      </section> : null}

      {stage === "settings" ? <section>
        <h1>一切就绪。</h1>
        {accessSteps}
        {agentPanel}
        <div className="actions">
          <button id="enter-workspace" type="button" disabled={busy} onClick={enterWorkspace}>进入工作区</button>
        </div>
      </section> : null}

      {management}
      {stage === "settings" || showUpdatesByDefault ? <UpdateControl host={host} defaultOpen={showUpdatesByDefault} /> : null}
      {/* The two circles stand alone; a failure there still offers the diagnostics in its message. */}
      {stage === "choose" && !showJoin ? null : <details><summary>诊断信息</summary>
        <pre id="diagnostics">{diagnostics}</pre>
        <button className="quiet" type="button" onClick={() => copy(diagnostics, "诊断信息已复制。")}>复制诊断信息</button>
      </details>}
    </main>
    {confirmAction ? <Dialog open title={{ stop: "确认停止 OC", signout: "确认退出登录", disconnect: "确认断开连接" }[confirmAction]} role="alertdialog"
      onOpenChange={(open) => { if (!open && !busy) setConfirmAction(null); }}>
      <p>{confirmAction === "stop" ? "停止后，你的 Agent 和其他设备会暂时无法使用 OC。数据不会删除。"
        : confirmAction === "signout" ? "退出这台电脑的登录？你的数据和其他设备不受影响。"
          : local ? "断开后这台电脑不再显示这个 OC，数据会完整保留，可以随时重新开始使用。"
            : "断开与这个 OC 的连接？那边的数据不受影响。"}</p>
      <button type="button" disabled={busy} onClick={() => setConfirmAction(null)}>取消</button>
      <button type="button" disabled={busy} onClick={() => {
        const action = confirmAction;
        setConfirmAction(null);
        if (action === "stop") void operation("正在停止 OC", () => host.server.invoke("stop"));
        else if (action === "signout") {
          setChained(false);
          void operationHost(host).auth.signOut().then(setAuth, () => setFeedback({ message: "退出没有完成，请重试。", error: true }));
        } else {
          const connection = operationHost(host);
          setChained(false); setChoice(null); forget(ONBOARDED_KEY); setOnboarded(false); setConnectedAgents(null);
          void operation("正在断开", () => connection.server.invoke("disconnect-view", { confirmed: true })).then(() => refreshAccess(connection));
        }
      }}>确认</button>
    </Dialog> : null}
  </div>;
}

function UpdateControl({ host, defaultOpen }: { host: NativeHost; defaultOpen: boolean }) {
  const [update, setUpdate] = useState<UpdateState | null>(null);
  const [working, setWorking] = useState(false);

  useEffect(() => {
    if (!host.updates) return;
    const off = host.updates.onChange(setUpdate);
    void host.updates.status().then(setUpdate, () => undefined);
    return off;
  }, [host]);

  if (!host.updates || host.platform !== "win32") return null;

  async function act(task: () => Promise<UpdateState>) {
    if (!host.updates || working) return;
    setWorking(true);
    try { setUpdate(await task()); } catch { /* The native state contains the safe user-facing error. */ }
    finally { setWorking(false); }
  }

  async function submitCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = String(new FormData(form).get("preview-code") ?? "");
    await act(() => host.updates!.authorize(code));
    form.reset();
  }

  const phase = update?.phase ?? "idle";
  return <details className="step oc-update" open={defaultOpen || undefined}>
    <summary>应用更新{phase === "available" || phase === "downloaded" ? ` · ${update?.availableVersion} 可用` : ""}</summary>
    <div className="oc-update__body" role="status" aria-live="polite">
      <p>当前版本：{update?.currentVersion ?? "正在读取"}。更新只从 OC 官网获取，并验证发布签名、文件大小和 SHA-256。</p>
      {update?.lastUpdate?.status === "accepted" ? <p className="oc-connection__success">
        上次升级到 {update.lastUpdate.candidateVersion} 已通过健康检查，数据和登录状态均已保留。
      </p> : null}
      {update?.lastUpdate?.status === "rolled-back" ? <p className="oc-connection__error">
        上次候选版本未通过健康检查，OC 已自动恢复到 {update.lastUpdate.rollbackVersion}。
      </p> : null}
      {update?.lastUpdate?.status === "rollback-failed" ? <p className="oc-connection__error">
        上次升级及自动回滚均未完成，请停止继续升级并导出诊断信息。
      </p> : null}
      {update?.lastUpdate?.status === "failed" ? <p className="oc-connection__error">
        上次升级在修改当前安装前已安全停止：{update.lastUpdate.failure ?? "前置检查未通过"}
      </p> : null}
      {update?.lastUpdate?.status === "started" ? <p className="oc-connection__error">
        上次升级没有生成完成回执，请先检查当前版本和诊断信息。
      </p> : null}
      {phase === "access-required" ? <form className="oc-update__access" onSubmit={(event) => { void submitCode(event); }}>
        <label>官网内测码<input name="preview-code" type="password" required minLength={20} maxLength={128} autoComplete="off" spellCheck={false} /></label>
        <p>内测码仅发送到官网换取当前设备的安全会话，不会保存到 OC 配置或日志。</p>
        <button type="submit" disabled={working}>验证并检查</button>
      </form> : null}
      {update?.error ? <p className="oc-connection__error">{update.error}</p> : null}
      {phase === "available" || phase === "downloading" || phase === "downloaded" ? <>
        <h2>OC {update?.availableVersion}</h2>
        <ul>{update?.releaseNotes.map((note) => <li key={note}>{note}</li>)}</ul>
      </> : null}
      {phase === "checking" ? <p>正在检查官网版本…</p> : null}
      {phase === "up-to-date" ? <p className="oc-connection__success">已是最新版本。</p> : null}
      {phase !== "access-required" && update?.rollbackReady
        ? <p className="oc-connection__success">当前版本已建立安全回滚基线。</p> : null}
      {phase !== "access-required" && update?.rollbackIssue
        ? <p className="oc-connection__error">暂不能一键升级：{update.rollbackIssue}</p> : null}
      {phase === "downloading" ? <p>正在下载并校验：{Math.round((update?.progress ?? 0) * 100)}%</p> : null}
      {phase === "installing" ? <p>正在关闭 OC 并安装更新…</p> : null}
      <div className="actions">
        {["idle", "up-to-date", "error"].includes(phase)
          ? <button className="secondary" type="button" disabled={working} onClick={() => { void act(() => host.updates!.check()); }}>检查更新</button> : null}
        {phase === "available"
          ? <button type="button" disabled={working} onClick={() => { void act(() => host.updates!.download()); }}>下载更新</button> : null}
        {phase === "downloaded"
          ? <button type="button" disabled={working || !update?.rollbackReady} onClick={() => { void act(() => host.updates!.install()); }}>升级并重启</button> : null}
      </div>
    </div>
  </details>;
}

function UninstallControl({ busy, onPrepare }: { busy: boolean; onPrepare: (confirmed: boolean) => Promise<void> }) {
  const [confirmed, setConfirmed] = useState(false);
  return <>
    <label className="consent"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />我确认准备卸载，并保留全部数据。</label>
    <button className="danger" type="button" disabled={busy} onClick={() => { void onPrepare(confirmed); }}>准备卸载</button>
  </>;
}
