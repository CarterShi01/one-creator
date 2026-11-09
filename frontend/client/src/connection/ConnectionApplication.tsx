import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import type { AuthState, ConnectionState, NativeHost, RuntimeResult, ServerCompatibility } from "../native";
import "./connection.css";

/**
 * The client's own first screen. A person who opens OC for the first time sees
 * one action — "开始使用" — which checks this computer, establishes the OC that
 * runs here and starts it (everything ships inside the application; nothing
 * else is installed). Afterwards the screen walks through the remaining steps
 * in order: confirm the OC belongs to them, sign this computer in, connect an
 * Agent, enter the Workspace. Connecting to an OC that runs elsewhere and every
 * management action stay available, but out of the first-run path.
 */

const PHASE_NAMES: Record<string, string> = {
  unconfigured: "尚未开始", ready: "运行中", offline: "正在启动", stopped: "已停止",
  "authorization-required": "待确认身份", error: "需要处理",
};

const AUTH_ERRORS: Record<string, string> = {
  keychain_unavailable: "系统钥匙串不可用，无法安全保存登录状态。",
};

type AgentKind = "claude-code" | "codex" | "other";

/** Where the private-cloud installation is explained (the official site). */
const OFFICIAL_SITE = "https://oc.enjoyapier.cloud";

interface Feedback { readonly message: string; readonly error: boolean }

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

/** Copy-ready connection instructions for each kind of Agent. */
function agentInstructions(kind: AgentKind, mcpUrl: string, guideUrl: string) {
  if (kind === "claude-code") {
    return {
      intro: "在终端里运行下面这一行，然后在 Claude Code 里输入 /mcp，按提示在浏览器中授权即可。",
      command: `claude mcp add --transport http oc ${mcpUrl}`,
    };
  }
  if (kind === "codex") {
    return {
      intro: "在终端里依次运行下面两行；第二行会打开浏览器完成授权。",
      command: `codex mcp add oc --url ${mcpUrl}\ncodex mcp login oc`,
    };
  }
  return {
    intro: "在你的 Agent 的 MCP（工具连接）设置里添加下面的地址；首次使用时会在浏览器中授权。也可以把第二段话直接发给 Agent，让它按指引自己完成接入。",
    command: `${mcpUrl}\n\n请按照 ${guideUrl} 的接入指引，把当前 Agent 接入我的 OC。请先说明会做哪些改动，经我确认后再执行。`,
  };
}

export function ConnectionApplication({ host }: { host: NativeHost }) {
  const query = new URLSearchParams(window.location.search);
  const prefilledEndpoint = query.get("endpoint") ?? "";
  const autoEnter = useRef(query.get("auto") === "1");
  const [state, setState] = useState<ConnectionState | null>(null);
  const [diagnostics, setDiagnostics] = useState("尚未读取");
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [compatibility, setCompatibility] = useState<ServerCompatibility | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [showJoin, setShowJoin] = useState(Boolean(prefilledEndpoint));
  const [agent, setAgent] = useState<AgentKind>("claude-code");
  const [copyNote, setCopyNote] = useState("");
  const [connectedAgents, setConnectedAgents] = useState(0);
  const busyRef = useRef(false);

  const render = useCallback((result: RuntimeResult) => {
    const next = stateOf(result);
    if (next) setState(next);
    setDiagnostics(JSON.stringify(result, null, 2));
  }, []);

  /** Run one host operation; progress and errors are reported in plain words. */
  const operation = useCallback(async (label: string, task: () => Promise<RuntimeResult | null | void>,
    { quiet = false }: { quiet?: boolean } = {}) => {
    if (busyRef.current) return null;
    busyRef.current = true;
    setBusy(true);
    if (!quiet) setFeedback({ message: `${label}…`, error: false });
    try {
      const result = await task();
      if (result) render(result);
      const problem = doctorProblem(result ?? null);
      if (problem) setFeedback({ message: problem, error: true });
      else if (!quiet) setFeedback(null);
      return result ?? null;
    } catch (error) {
      let message = error instanceof Error ? error.message : "操作没有完成，请重试。";
      try { render(await host.server.invoke("status")); }
      catch { message += "\n暂时无法读取 OC 的状态。"; }
      setFeedback({ message, error: true });
      return null;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }, [host, render]);

  const refreshAccess = useCallback(async () => {
    const [authState, compatible] = await Promise.all([
      host.auth.status().catch(() => null),
      host.server.compatibility().catch(() => null),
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
      if (current?.mode === "create" && current.phase === "stopped" && current.local?.installed) {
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
  const instructions = endpoint ? agentInstructions(agent, mcpUrl, guideUrl) : null;

  const enterWorkspace = () => { window.location.assign("/cockpit"); };

  useEffect(() => {
    // An Agent that completed MCP authorization (or a classic enrollment)
    // holds an Agent credential of this Account: show it as connected.
    if (!signedIn || !reachable) return;
    let stopped = false;
    const check = async () => {
      try {
        const response = await host.api.request({ path: "/v1/account/hands" });
        if (response.status !== 200) return;
        const hands = (JSON.parse(response.body)?.hands ?? []) as { kind?: string; revoked?: boolean }[];
        const count = hands.filter((row) => (row.kind === "oauth_mcp" || row.kind === "hand") && !row.revoked).length;
        if (!stopped) setConnectedAgents(count);
      } catch { /* offline: keep the last observation */ }
    };
    void check();
    const timer = window.setInterval(() => { void check(); }, 5000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [host, signedIn, reachable]);

  useEffect(() => {
    // At application start, go straight to the Workspace when this computer is
    // already connected, signed in and compatible with the server.
    if (autoEnter.current && workspaceReady) { autoEnter.current = false; enterWorkspace(); }
    else if (autoEnter.current && state && auth && compatibility) autoEnter.current = false;
  }, [workspaceReady, state, auth, compatibility]);

  async function start() {
    // Clicking "开始使用" is the person's consent to run OC on this computer.
    const checked = await operation("正在检查这台电脑", () => host.server.invoke("doctor"));
    if (!checked || checked.doctor?.host_ready !== true) return;
    await operation("正在准备你的 OC，首次大约需要一两分钟", () => host.server.invoke("create", { confirmed: true }));
    await refreshAccess();
  }

  async function confirmOwner() {
    const result = await operation("正在打开身份确认页面", () => host.server.invoke("owner-continue", { confirmed: true }));
    const next = stateOf(result);
    const url = next?.phase === "authorization-required" ? next.authorization?.verificationUrl : null;
    if (url) {
      await host.openExternal(url);
      setFeedback({ message: "已在浏览器中打开确认页面。确认后回到这里点击「我已确认」。", error: false });
    }
  }

  async function signIn() {
    setFeedback({ message: "已在浏览器中打开登录页；完成后会自动回到这里。", error: false });
    try {
      const next = await host.auth.signIn();
      setAuth(next);
      await refreshAccess();
      setFeedback(null);
    } catch (error) {
      setFeedback({ message: error instanceof Error ? error.message : "登录没有完成，请重试。", error: true });
      await refreshAccess();
    }
  }

  async function submitJoin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target = String(new FormData(event.currentTarget).get("endpoint") ?? "").trim();
    await operation("正在连接", () => host.server.invoke("connect-view", { endpoint: target, confirmed: true }));
    await refreshAccess();
  }

  function copy(text: string, done: string) {
    void navigator.clipboard.writeText(text).then(() => setCopyNote(done), () => setCopyNote("复制被阻止了，请手动选择上面的文字复制。"));
  }

  return <div className="oc-connection" data-platform={host.platform}>
    <header className="oc-connection__header" data-connection-header>
      <button className="oc-connection__brand" type="button" aria-label="应用菜单" onClick={() => { void host.openMenu(); }}>
        <svg className="oc-connection__mark" viewBox="0 0 40 40" aria-hidden="true"><circle className="mark-core" cx="20" cy="20" r="7.5" /><path d="M20 2.8v7M20 30.2v7M2.8 20h7M30.2 20h7M7.8 7.8l4.9 4.9M27.3 27.3l4.9 4.9M32.2 7.8l-4.9 4.9M12.7 27.3l-4.9 4.9" /><circle className="mark-pulse" cx="32.2" cy="7.8" r="2" /></svg>
        <strong>OC</strong>
      </button>
      <p className="oc-connection__promise">你的上下文，持续相连。</p>
      <span className="oc-connection__summary">
        <span id="role-label">{local ? "在这台电脑上运行" : state?.mode === "join" ? "已连接其他电脑上的 OC" : "欢迎"}</span>
        <small id="connection-location" title={endpoint ?? ""}>{state?.mode === "join" ? endpoint : ""}</small>
      </span>
      <span id="phase" className="oc-connection__badge" data-phase={state?.phase ?? "checking"}>{PHASE_NAMES[state?.phase ?? ""] ?? "正在检查"}</span>
    </header>
    <main className="oc-connection__main">
      {feedback ? <div id="feedback" className="oc-connection__feedback" role="status" aria-live="polite" data-error={feedback.error}>
        {feedback.message}
        {feedback.error ? <div className="actions">
          <button className="quiet" type="button" disabled={busy} onClick={() => { void operation("正在重新检查", () => host.server.invoke(configured ? "status" : "doctor")).then(refreshAccess); }}>重试</button>
          <button className="quiet" type="button" onClick={() => copy(diagnostics, "诊断信息已复制，可以发给我们的支持人员。")}>复制诊断信息</button>
        </div> : null}
      </div> : null}

      {!configured ? <section aria-label="开始使用">
        <h1>欢迎使用 OC</h1>
        <p>OC 会在这台电脑上运行。你的项目和资料都只保存在这台电脑里，不需要安装任何其他软件。</p>
        <div className="actions">
          <button id="create-submit" type="button" disabled={busy} onClick={() => { void start(); }}>开始使用</button>
        </div>
        {!showJoin
          ? <p><button id="choose-join" className="quiet" type="button" disabled={busy} onClick={() => setShowJoin(true)}>已经在另一台电脑或服务器上使用 OC？连接到它</button></p>
          : <form onSubmit={(event) => { void submitJoin(event); }}>
            <h2>连接到已有的 OC</h2>
            <label>OC 地址<input id="endpoint" name="endpoint" type="url" required placeholder="https://oc.example.com" autoComplete="url" spellCheck={false} defaultValue={prefilledEndpoint} /></label>
            <p>粘贴那台电脑或服务器上 OC 的地址即可，不需要密码。连接后用你的 OC 账户登录这台电脑。</p>
            <div className="actions">
              <button type="submit" disabled={busy}>连接</button>
              <button className="quiet" type="button" disabled={busy} onClick={() => setShowJoin(false)}>返回</button>
            </div>
          </form>}
      </section> : <section>
        <h1>{workspaceReady ? "一切就绪。" : local ? "你的 OC 已在这台电脑上运行。" : "已连接到你的 OC。"}</h1>

        {ownerPending ? <section id="authorization-step" className="step">
          <h2>第一步：确认这是你的 OC</h2>
          <p>在浏览器中用你的 OC 账户确认一次，以后就不需要再做这一步。</p>
          <div className="actions">
            <button id="owner-continue" type="button" disabled={busy} onClick={() => { void confirmOwner(); }}>{verificationUrl ? "我已确认" : "在浏览器中确认"}</button>
            {verificationUrl ? <button className="quiet" type="button" disabled={busy} onClick={() => { void host.openExternal(verificationUrl); }}>重新打开确认页面</button> : null}
          </div>
        </section> : null}

        <section className="step" aria-label="这台电脑的登录">
          <h2>{ownerPending ? "第二步：" : ""}登录这台电脑</h2>
          {signedIn ? <p>已登录{auth?.account ? `：${auth.account}` : ""}。</p>
            : auth?.phase === "waiting" ? <p>已在浏览器中打开登录页；完成后会自动回到这里。</p>
              : <p>用你的 OC 账户登录。登录在浏览器中完成，登录状态只保存在这台电脑上。</p>}
          {auth?.error ? <p className="oc-connection__error">{AUTH_ERRORS[auth.error] ?? auth.error}</p> : null}
          {compatibility && !compatibility.compatible ? <p className="oc-connection__error">
            {compatibility.reason === "unsupported_api_contract" ? "这个 OC 的版本与当前应用不匹配，请把两边都更新到最新版本。" : "暂时无法确认 OC 的版本，请稍后重试。"}
          </p> : null}
          <div className="actions">
            {!signedIn ? <button id="sign-in" type="button" disabled={busy || !reachable || ownerPending || auth?.phase === "waiting"} onClick={() => { void signIn(); }}>登录</button> : null}
            {auth?.phase === "waiting" ? <button className="quiet" type="button" onClick={() => { void host.auth.cancel().then(setAuth); }}>取消登录</button> : null}
          </div>
        </section>

        {endpoint && instructions ? <section className="agent-instructions" aria-labelledby="agent-title">
          <h2 id="agent-title">{ownerPending ? "第三步：" : ""}连接你的 Agent</h2>
          {connectedAgents > 0 ? <p id="agent-connected" className="oc-connection__success" role="status">✓ 已有 Agent 连接到这个 OC。</p> : null}
          <div className="choices" role="group" aria-label="选择你使用的 Agent">
            {([["claude-code", "Claude Code"], ["codex", "Codex"], ["other", "其他 Agent"]] as const).map(([kind, name]) =>
              <button key={kind} id={`agent-${kind}`} className="choice" type="button" aria-pressed={agent === kind} onClick={() => { setAgent(kind); setCopyNote(""); }}>
                <strong>{name}</strong>
              </button>)}
          </div>
          <p>{instructions.intro}</p>
          <pre id="agent-prompt">{instructions.command}</pre>
          <div className="actions">
            <button className="secondary" type="button" onClick={() => copy(instructions.command, "已复制。")}>复制</button>
            <button className="quiet" type="button" onClick={() => { void host.openExternal(guideUrl); }}>查看完整接入说明</button>
          </div>
          <p role="status" aria-live="polite">{copyNote}</p>
          {local ? <p className="oc-connection__note">这台电脑上的 OC 只接受这台电脑上的应用和 Agent 连接。要用手机、其他电脑或运行在云端的 Agent 访问，请把 OC 安装到你自己的云服务器上；这台电脑上的数据可以备份后恢复到服务器。<button className="quiet" type="button" onClick={() => { void host.openExternal(`${OFFICIAL_SITE}/#linux-headless`); }}>查看服务器安装方法</button></p> : null}
        </section> : null}

        <div className="actions">
          <button id="enter-workspace" type="button" disabled={!workspaceReady || busy} onClick={enterWorkspace}>进入工作区</button>
        </div>

        <details className="step"><summary>管理</summary>
          <div className="actions">
            {local ? <button className="secondary" type="button" disabled={busy} onClick={() => { void operation("正在启动 OC", () => host.server.invoke("start")); }}>启动 OC</button> : null}
            {local ? <button className="quiet" type="button" disabled={busy}
              onClick={() => { if (window.confirm("停止后，你的 Agent 和其他设备会暂时无法使用 OC。数据不会删除。")) void operation("正在停止 OC", () => host.server.invoke("stop")); }}>停止 OC</button> : null}
            <button className="quiet" type="button" onClick={() => { void host.openAccount(); }}>账户与套餐</button>
            {signedIn ? <button className="quiet" type="button" disabled={busy}
              onClick={() => { if (window.confirm("退出这台电脑的登录？你的数据和其他设备不受影响。")) void host.auth.signOut().then(setAuth); }}>退出登录</button> : null}
            <button id="disconnect" className="quiet" type="button" disabled={busy}
              onClick={() => { if (window.confirm(local ? "断开后这台电脑不再显示这个 OC，数据会完整保留，可以随时重新开始使用。" : "断开与这个 OC 的连接？那边的数据不受影响。")) void operation("正在断开", () => host.server.invoke("disconnect-view", { confirmed: true })).then(refreshAccess); }}>断开</button>
          </div>
          <details><summary>卸载应用前</summary>
            <p>{state?.execution?.owned || state?.execution?.enabled
              ? "旧版应用曾在这台电脑上启用执行组件。准备卸载会先停止它们；你的项目数据保持不变。"
              : "准备卸载只会清理这个应用的连接设置，你的项目数据始终保留。"}</p>
            <UninstallControl busy={busy} onPrepare={async (confirmed) => {
              const result = await operation("正在准备卸载", () => host.server.invoke("prepare-uninstall", { confirmed }));
              if (result?.safeToUninstall) setFeedback({ message: "已准备好卸载，数据已保留。现在可以关闭 OC 并在系统设置中移除这个应用。", error: false });
            }} />
          </details>
        </details>
      </section>}
      <details><summary>诊断信息</summary>
        <pre id="diagnostics">{diagnostics}</pre>
        <button className="quiet" type="button" onClick={() => copy(diagnostics, "诊断信息已复制。")}>复制诊断信息</button>
      </details>
    </main>
  </div>;
}

function UninstallControl({ busy, onPrepare }: { busy: boolean; onPrepare: (confirmed: boolean) => Promise<void> }) {
  const [confirmed, setConfirmed] = useState(false);
  return <>
    <label className="consent"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />我确认准备卸载，并保留全部数据。</label>
    <button className="danger" type="button" disabled={busy} onClick={() => { void onPrepare(confirmed); }}>准备卸载</button>
  </>;
}
