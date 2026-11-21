import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { operationHost, type AuthState, type ConnectionState, type NativeHost, type RuntimeResult, type ServerCompatibility, type UpdateState } from "../native";
import { currentOperationId } from "@/platform/diagnostics";
import { BrandMark, Dialog } from "@/ui/primitives";
import { navigateClient } from "../router";
import { useConnectionState } from "@/query/connection-state";
import { agentConnectCommands, agentConnectSentence } from "@/query";
import { onboardingPhases, redactedState } from "./phases";
import "./connection.css";

/**
 * The client's own first screen.
 *
 * A person who opens OC for the first time is guided through three steps:
 *
 * 1. 启动或连接 — exactly two choices: run OC on this computer, or connect to an
 *    OC they already have. Nothing asks them to "sign in first": there is no
 *    account state in this application to sign in to.
 * 2. 在浏览器确认 — the real actions that need the person: claiming a new OC as
 *    theirs, then allowing this computer to connect. The browser opens by
 *    itself for each, one after the other, and this screen continues by itself
 *    when the server says it is done. Nothing here can be marked as done by a
 *    click, a stored flag or an opened window.
 * 3. 连接第一个 Agent — one command for Claude Code or Codex, or one sentence for
 *    any other Agent: connecting is an MCP address and one browser consent, and
 *    never goes through this application. As soon as an Agent is connected the
 *    client opens the Workspace on Agent › 连接.
 *
 * Someone who has finished this before sees the same screen as plain connection
 * settings; management, uninstall preparation and diagnostics stay below.
 */

const PHASE_NAMES: Record<string, string> = {
  unconfigured: "尚未开始", ready: "运行中", offline: "正在启动", stopped: "已停止",
  "authorization-required": "等待你确认", error: "需要处理",
};

/** Why a device sign-in ended without connecting, in the person's words. */
const AUTH_FAILURES: Record<string, string> = {
  cancelled: "",
  superseded: "",
  timeout: "等了很久没有等到浏览器里的确认。可以再试一次。",
  access_denied: "你在浏览器里选择了不允许，这台电脑没有连接。",
  identity_not_linked: "浏览器里登录的账号不是这个 OC 的所有者。请换用认领这个 OC 的账号，再试一次。",
  sign_in_failed: "浏览器里的登录没有完成。可能是登录服务暂时不可用——你已经在用的 OC 不受影响，请稍后再试。",
  account_not_active: "这个账号在这个 OC 上尚未启用。",
  exchange_failed: "连接没有完成，请再试一次。",
  connection_changed: "",
  browser_unavailable: "无法打开系统浏览器。请确认这台电脑有默认浏览器，然后再试一次。",
  keychain_unavailable: "系统钥匙串不可用，无法安全保存这台电脑的登录状态。",
};

type KnownAgent = "claude" | "codex" | "other";
type Stage = "checking" | "choose" | "finish" | "agent" | "settings";

/** Where the private-cloud installation is explained (the official site). */
const OFFICIAL_SITE = "https://oc.enjoyapier.cloud";
/** The Workspace view a newly connected Agent appears in. */
const AGENT_CONNECTIONS_PATH = "/cockpit?v=agent";
/** Agents known to connect over MCP; any other MCP-capable Agent works the same way. */
const SUPPORTED_AGENTS = [
  "Claude Code", "Codex", "Cursor", "OpenCode", "Qwen Code", "Kimi", "Kiro", "Goose", "Antigravity", "Pi", "GitHub Copilot",
] as const;
const STEPS = ["启动或连接", "在浏览器确认", "连接 Agent"] as const;
/**
 * Written by releases that had a "sign in first" page. It never proved
 * anything; it is removed on sight and never read as a state.
 */
const LEGACY_SIGNED_IN_KEY = "oc.client.first-run.signed-in";
const ONBOARDED_KEY = "oc.client.first-run.done";
const OWNER_POLL_MS = 3000;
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

/** An OC address as a person recognises it; null when it is not a usable address. */
function addressOf(value: string): { readonly origin: string; readonly host: string } | null {
  try {
    const url = new URL(value.trim());
    if (!["https:", "http:"].includes(url.protocol)) return null;
    return { origin: url.origin, host: url.host };
  } catch { return null; }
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
  const linkedEndpoint = query.get("endpoint") ?? "";
  const showUpdatesByDefault = query.get("updates") === "1";
  const autoEnter = useRef(query.get("auto") === "1");
  const [state, setState] = useState<ConnectionState | null>(null);
  const [lastResult, setLastResult] = useState<RuntimeResult | null>(null);
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [compatibility, setCompatibility] = useState<ServerCompatibility | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [showJoin, setShowJoin] = useState(Boolean(linkedEndpoint));
  /** An OC address that arrived by link (or was typed): shown for the person to confirm. */
  const [joinTarget, setJoinTarget] = useState(linkedEndpoint);
  const [agentKind, setAgentKind] = useState<KnownAgent>("claude");
  const [copyNote, setCopyNote] = useState("");
  /** `null` until the first answer, so "no Agent yet" is never assumed. */
  const [connectedAgents, setConnectedAgents] = useState<number | null>(null);
  const [onboarded, setOnboarded] = useState(() => remembered(ONBOARDED_KEY));
  const [accountNote, setAccountNote] = useState("");
  const [confirmAction, setConfirmAction] = useState<"stop" | "signout" | "disconnect" | null>(null);
  const [choice, setChoice] = useState<"local" | "remote" | null>(null);
  const [leaving, setLeaving] = useState(false);
  const busyRef = useRef(false);
  /** True once the person chose 本地启动 or 连接 in this visit: the confirmations then follow on their own. */
  const [chained, setChained] = useState(false);
  const chainedRef = useRef(false);
  /** The claim page this visit has already opened; a different one means the link was replaced. */
  const openedClaim = useRef<string | null>(null);
  const [claimReplaced, setClaimReplaced] = useState(false);
  const signInStarted = useRef(false);
  const flowOperation = useRef<string | null>(null);
  /** True once this visit has seen the OC without any Agent, so a later Agent is the first one. */
  const sawNoAgent = useRef(false);

  useEffect(() => { forget(LEGACY_SIGNED_IN_KEY); }, []);
  useEffect(() => { chainedRef.current = chained; }, [chained]);

  const render = useCallback((result: RuntimeResult) => {
    const next = stateOf(result);
    if (next) setState(next);
    setLastResult(result);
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

  /** Counts what the native host announced, so an older answer can never replace a newer state. */
  const authVersion = useRef(0);
  const refreshAccess = useCallback(async (connection = host) => {
    const asked = authVersion.current;
    const [authState, compatible] = await Promise.all([
      connection.auth.status().catch(() => null),
      connection.server.compatibility().catch(() => null),
    ]);
    if (asked === authVersion.current) setAuth(authState);
    setCompatibility(compatible);
  }, [host]);

  useEffect(() => {
    const offState = host.server.onState((next) => { setState(next); void refreshAccess(); });
    const offAuth = host.auth.onChange((next) => { authVersion.current += 1; setAuth(next); void refreshAccess(); });
    void (async () => {
      // Keep the restored status and the automatic restart in one scoped
      // native session. Reading status can discover the persisted endpoint
      // and advance its connection epoch; start must use that new epoch.
      const connection = operationHost(host);
      const result = await operation("正在读取 OC 状态", () => connection.server.invoke("status"), { quiet: true });
      const current = stateOf(result);
      // A deliberate Stop is reported as ``stopped``; an installer replacement
      // can terminate the owned process tree before the replacement Client
      // starts, which is reported as ``offline``. Both retain the same local
      // Instance and should resume on application launch.
      if (current?.mode === "create" && (current.phase === "stopped" || current.phase === "offline") && current.local?.installed) {
        await operation("正在启动你的 OC", () => connection.server.invoke("start"));
      }
      await refreshAccess(connection);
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
  const securityCode = ownerPending ? state?.authorization?.securityCode ?? null : null;
  const endpoint = state?.endpoint ?? null;
  const guideUrl = endpoint ? `${endpoint}/setup` : "";
  const mcpUrl = endpoint ? `${endpoint}/mcp` : "";
  const sentence = endpoint ? agentConnectSentence(endpoint) : "";
  const commands = endpoint ? agentConnectCommands(mcpUrl) : [];
  const command = commands.find((item) => item.id === agentKind) ?? null;
  const stage: Stage = !state ? "checking"
    : !configured ? "choose"
      : !workspaceReady ? "finish"
        : onboarded ? "settings"
          : connectedAgents === null ? "checking" : "agent";
  const authFailure = !signedIn && auth?.phase !== "waiting" ? AUTH_FAILURES[auth?.failure ?? ""] ?? "" : "";
  const phases = onboardingPhases({ state, auth, compatibility, connectedAgents, creating: choice === "local" && busy });
  const diagnostics = JSON.stringify({ phases, ...(lastResult ? { last: redactedState(lastResult) } : {}) }, null, 2);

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
    // already connected, signed in and compatible with the server. Once the
    // first status says it is unconfigured, consume the launch intent: a
    // connection the person starts moments later must still show onboarding.
    if (!autoEnter.current || !state) return;
    if (!state.mode) { autoEnter.current = false; return; }
    if (workspaceReady) { autoEnter.current = false; remember(ONBOARDED_KEY); navigateClient("/cockpit"); }
    else if (auth && compatibility) autoEnter.current = false;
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

  async function start() {
    flowOperation.current = currentOperationId();
    const connection = operationHost(host, flowOperation.current);
    // Choosing 本地启动 is the person's consent to run OC on this computer.
    setChoice("local");
    openedClaim.current = null; signInStarted.current = false; setClaimReplaced(false);
    const checked = await operation("正在检查这台电脑", () => connection.server.invoke("doctor"));
    if (!checked || checked.doctor?.host_ready !== true) { setChoice(null); return; }
    setChained(true);
    const created = await operation("正在准备你的 OC，首次大约需要一两分钟", () => connection.server.invoke("create", { confirmed: true }));
    if (!stateOf(created)?.mode) { setChained(false); setChoice(null); }
    await refreshAccess(connection);
  }

  /** Show the claim page. The address comes from this OC itself, never from this page. */
  const openClaim = useCallback(async (url: string, connection: NativeHost) => {
    openedClaim.current = url;
    setClaimReplaced(false);
    if (connection.openOwnerClaim) await connection.openOwnerClaim();
    else await connection.openExternal(url);
  }, []);

  /**
   * Ask the OC whether it has been claimed, finishing its Owner when it has.
   * A quiet call is the automatic re-check; only the person's own action (or
   * the first step after their choice) opens the browser.
   */
  const confirmOwner = useCallback(async ({ quiet = false }: { quiet?: boolean } = {}) => {
    const connection = operationHost(host, currentOperationId() ?? flowOperation.current);
    const result = await operation("正在打开认领页面", () => connection.server.invoke("owner-continue", { confirmed: true }), { quiet, background: quiet });
    const next = stateOf(result);
    const url = next?.phase === "authorization-required" ? next.authorization?.verificationUrl : null;
    if (url && (!quiet || (chainedRef.current && openedClaim.current === null))) {
      try {
        await openClaim(url, connection);
        setFeedback(null);
      } catch (error) {
        setFeedback({ message: error instanceof Error ? error.message : "无法打开浏览器。", error: true });
      }
    } else if (url && openedClaim.current !== null && openedClaim.current !== url) {
      // The link the browser shows has expired and was replaced. A new tab is
      // not opened behind the person's back; they are told and can reopen.
      setClaimReplaced(true);
    }
    if (next && next.phase !== "authorization-required") await refreshAccess(connection);
  }, [host, operation, refreshAccess, openClaim]);

  const signIn = useCallback(async () => {
    const connection = operationHost(host, currentOperationId() ?? flowOperation.current);
    setFeedback(null);
    try {
      // Resolves only after the server exchanged the one-time code and this
      // computer sealed the credential; anything else comes back signed out.
      const next = await connection.auth.signIn();
      authVersion.current += 1;
      setAuth(next);
      await refreshAccess(connection);
    } catch (error) {
      setFeedback({ message: error instanceof Error ? error.message : "连接没有完成，请重试。", error: true });
      await refreshAccess(connection);
    }
  }, [host, refreshAccess]);

  useEffect(() => {
    // The claim is re-checked by itself until the server says it was accepted:
    // right after the person's choice, and equally when they come back to an
    // OC whose claim page is already open somewhere.
    if (!ownerPending || busy) return;
    if (!chained && !verificationUrl) return;
    if (chained && openedClaim.current === null && !verificationUrl) void confirmOwner();
    else if (chained && openedClaim.current === null && verificationUrl) {
      void openClaim(verificationUrl, operationHost(host, flowOperation.current)).then(
        () => { void confirmOwner({ quiet: true }); },
        () => {
          setFeedback({ message: "无法打开浏览器。请点「重新打开浏览器」再试一次。", error: true });
        },
      );
    }
    const timer = window.setInterval(() => { void confirmOwner({ quiet: true }); }, OWNER_POLL_MS);
    return () => window.clearInterval(timer);
  }, [chained, ownerPending, verificationUrl, confirmOwner, openClaim, host, busy]);

  useEffect(() => {
    // ...followed by this computer's authorization, which reuses the same browser session.
    if (!chained || signInStarted.current) return;
    if (!configured || !reachable || ownerPending || !auth || auth.phase !== "signed_out") return;
    if (compatibility && !compatibility.compatible) return;
    signInStarted.current = true;
    void signIn();
  }, [chained, configured, reachable, ownerPending, auth, compatibility, signIn]);

  const connectTo = useCallback(async (target: string) => {
    flowOperation.current = currentOperationId();
    const connection = operationHost(host, flowOperation.current);
    setChoice("remote");
    openedClaim.current = null; signInStarted.current = false;
    const joined = await operation("正在连接", () => connection.server.invoke("connect-view", { endpoint: target, confirmed: true }));
    if (!stateOf(joined)?.mode) { setChoice(null); return; }
    // Before anyone is asked to approve anything: is this address an OC this
    // application can work with? If not, nothing stays connected.
    const compatible = await connection.server.compatibility().catch(() => null);
    if (compatible && !compatible.compatible && ["unknown_server", "server_info_unavailable", "unsupported_api_contract"].includes(compatible.reason ?? "")) {
      await operation("正在取消连接", () => connection.server.invoke("disconnect-view", { confirmed: true }), { quiet: true });
      setChoice(null);
      setFeedback({
        message: compatible.reason === "unsupported_api_contract"
          ? "这个 OC 的版本与当前应用不匹配。请把 OC 和这个应用都更新到最新版本后再连接。"
          : "这个地址上没有找到 OC。请检查地址是否正确。",
        error: true,
      });
      await refreshAccess(connection);
      return;
    }
    setJoinTarget("");
    await refreshAccess(connection);
    setChained(true);
  }, [host, operation, refreshAccess]);

  useEffect(() => {
    // An OC address arrived by link. It is shown for the person to confirm —
    // unless they asked for exactly this a moment ago by pressing 从我的账户选择,
    // which the native host (not this page, not the link) remembers.
    if (!linkedEndpoint || !state) return;
    window.history.replaceState(null, "", "/connect");
    if (configured) {
      if (endpoint !== addressOf(linkedEndpoint)?.origin) {
        setFeedback({ message: `这台电脑已经连接了一个 OC。要改为连接 ${addressOf(linkedEndpoint)?.host ?? "另一个 OC"}，请先在下方「管理」里断开当前连接。`, error: false });
      }
      return;
    }
    setShowJoin(true);
    setJoinTarget(linkedEndpoint);
    setAccountNote("");
    void (async () => {
      const chosen = await host.takeChosenOc?.().catch(() => null);
      if (chosen?.origin && chosen.origin === addressOf(linkedEndpoint)?.origin) await connectTo(linkedEndpoint);
    })();
  // Only a newly arrived link (or the first known state) starts this.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [linkedEndpoint, Boolean(state)]);

  async function chooseFromAccount() {
    setAccountNote("");
    try {
      if (host.chooseAccountOc) await host.chooseAccountOc();
      else await host.openAccount();
      setAccountNote("已在浏览器中打开你的账户。选好要连接的 OC 后，会自动回到这里。");
    } catch (error) {
      setAccountNote(`${error instanceof Error ? error.message : "暂时打不开账户页面。"}\n也可以展开下方，直接输入 OC 的地址。`);
    }
  }

  function submitAddress(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target = String(new FormData(event.currentTarget).get("endpoint") ?? "").trim();
    void connectTo(target);
  }

  /** Stop following the confirmations. Nothing that already exists is changed. */
  function cancelFlow() {
    setChained(false);
    setFeedback(null);
    if (auth?.phase === "waiting") void host.auth.cancel().then((next) => { authVersion.current += 1; setAuth(next); }, () => undefined);
  }

  function skipAgent() { finishOnboarding(); navigateClient("/cockpit"); }

  function copy(text: string, done: string) {
    void navigator.clipboard.writeText(text).then(() => setCopyNote(done), () => setCopyNote("复制被阻止了，请手动选择上面的文字复制。"));
  }

  const agentPanel = endpoint ? <section className="agent-instructions" aria-labelledby="agent-title">
    <h2 id="agent-title">{stage === "agent" ? "选择你的 Agent" : "连接 Agent"}</h2>
    {(connectedAgents ?? 0) > 0 ? <p id="agent-connected" className="oc-connection__success" role="status">✓ 已有 Agent 连接到这个 OC。</p> : null}
    <p>连接一个 Agent 只有两样东西：这个 OC 的 MCP 地址，和你在浏览器里同意一次。{local ? "在这台电脑上的 Agent 里做就行。" : "在 Agent 所在的电脑上做就行，那台电脑不需要安装 OC。"}</p>
    <div className="choices" role="group" aria-label="选择你使用的 Agent">
      {([["claude", "Claude Code"], ["codex", "Codex"], ["other", "其他 Agent"]] as const).map(([kind, name]) =>
        <button key={kind} id={`agent-${kind}`} className="choice" type="button" aria-pressed={agentKind === kind} onClick={() => { setAgentKind(kind); setCopyNote(""); }}>
          <strong>{name}</strong>
        </button>)}
    </div>
    {command ? <>
      <p>在终端里运行：</p>
      <pre id="agent-command">{command.lines.join("\n")}</pre>
      <p>{command.then}</p>
      <div className="actions">
        <button id="copy-agent-command" type="button" onClick={() => copy(command.lines.join("\n"), "命令已复制，去 Agent 的终端里运行吧。")}>复制命令</button>
        <button className="quiet" type="button" onClick={() => { void host.openExternal(guideUrl); }}>查看完整接入说明</button>
      </div>
    </> : <>
      <p>把这句话发给它。支持 MCP 的 Agent 会自己添加这个地址并发起登录，过程中需要你在浏览器里同意一次。</p>
      <pre id="agent-prompt">{sentence}</pre>
      <div className="actions">
        <button id="copy-agent-prompt" type="button" onClick={() => copy(sentence, "已复制，去发给你的 Agent 吧。")}>复制这句话</button>
        <button className="quiet" type="button" onClick={() => { void host.openExternal(guideUrl); }}>查看完整接入说明</button>
      </div>
      <div className="oc-connection__agents" aria-label="支持的 Agent">
        <span>支持</span>
        <ul>{SUPPORTED_AGENTS.map((name) => <li key={name}><i aria-hidden="true">{name.slice(0, 1)}</i>{name}</li>)}
          <li data-more>以及其他支持 MCP 的 Agent</li></ul>
      </div>
    </>}
    <p role="status" aria-live="polite">{copyNote}</p>
    <p className="oc-connection__note">你在浏览器里同意之后，这个 Agent 就会出现在「Agent 与连接」里。少数不能自己打开浏览器的 Agent 会给你一段一次性验证码，把它交回同一段对话即可；验证码不是密码，只能用一次。</p>
    {local ? <p className="oc-connection__note">这台电脑上的 OC 只接受这台电脑上的应用和 Agent 连接。要用手机、其他电脑或运行在云端的 Agent 访问，请把 OC 安装到你自己的云服务器上；这台电脑上的数据可以备份后恢复到服务器。<button className="quiet" type="button" onClick={() => { void host.openExternal(`${OFFICIAL_SITE}/#linux-headless`); }}>查看服务器安装方法</button></p> : null}
  </section> : null;

  const ownerStep = ownerPending ? <section id="authorization-step" className="step" data-state={chained ? "waiting" : "todo"}>
    <h2>认领这个 OC</h2>
    {chained
      ? <p role="status">已在浏览器中打开认领页面。在那里点「认领这个 OC」，这里会自动继续，不需要回来点任何按钮。</p>
      : <p>这个 OC 还没有归属。在浏览器里用你的 OC 账号认领一次，它就是你的，以后不再需要这一步。认领只关联身份与套餐，不上传你的工作内容。</p>}
    {securityCode ? <p>浏览器页面上的安全码应以 <code id="owner-security-code">{securityCode}</code> 开头。</p> : null}
    {claimReplaced ? <p className="oc-connection__error" role="alert">之前打开的认领链接已经过期，已为你换了一个新的。请点「重新打开浏览器」。</p> : null}
    <div className="actions">
      {chained
        ? <>
          <button id="owner-reopen" className="secondary" type="button" disabled={busy || !verificationUrl}
            onClick={() => { if (verificationUrl) void openClaim(verificationUrl, operationHost(host)).catch(() => setFeedback({ message: "无法打开浏览器。", error: true })); }}>重新打开浏览器</button>
          <button id="owner-cancel" className="quiet" type="button" onClick={cancelFlow}>取消</button>
        </>
        : <button id="owner-continue" type="button" disabled={busy} onClick={() => { openedClaim.current = null; setChained(true); }}>在浏览器中认领</button>}
    </div>
  </section> : null;

  const deviceStep = <section id="device-step" className="step" aria-label="允许这台电脑连接"
    data-state={signedIn ? "done" : auth?.phase === "waiting" ? "waiting" : "todo"}>
    <h2>允许这台电脑连接</h2>
    {signedIn ? <p className="oc-connection__success" role="status">✓ 这台电脑已连接{auth?.account ? `：${auth.account}` : ""}。</p>
      : auth?.phase === "waiting" ? <p role="status">已在浏览器中打开。点「允许这台电脑」后，这里会自动继续。浏览器里已经登录的话，只需要点这一次。</p>
        : ownerPending ? <p>认领完成后，浏览器会自动再打开一次，请你允许这台电脑连接。</p>
          : <p>在浏览器里允许这台电脑以你的身份使用这个 OC。登录状态只保存在这台电脑的系统钥匙串里，可以随时单独撤销。</p>}
    {authFailure ? <p id="device-error" className="oc-connection__error" role="alert">{authFailure}</p> : null}
    {compatibility && !compatibility.compatible && configured && reachable ? <p className="oc-connection__error">
      {compatibility.reason === "unsupported_api_contract" ? "这个 OC 的版本与当前应用不匹配，请把两边都更新到最新版本。" : "暂时无法确认 OC 的版本，请稍后重试。"}
    </p> : null}
    <div className="actions">
      {!signedIn && auth?.phase !== "waiting" ? <button id="sign-in" type="button" disabled={busy || !reachable || ownerPending}
        onClick={() => { void signIn(); }}>{authFailure ? "再试一次" : "在浏览器中允许"}</button> : null}
      {auth?.phase === "waiting" ? <>
        <button id="sign-in-reopen" className="secondary" type="button" onClick={() => { void host.auth.reopen?.().catch(() => setFeedback({ message: "无法打开浏览器。", error: true })); }}>重新打开浏览器</button>
        <button id="sign-in-cancel" className="quiet" type="button" onClick={cancelFlow}>取消</button>
      </> : null}
    </div>
  </section>;

  const accessSteps = <>{ownerStep}{deviceStep}</>;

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
        if (result?.safeToUninstall) forget(ONBOARDED_KEY);
        if (result?.safeToUninstall) setFeedback({ message: host.platform === "darwin"
          ? "已准备好卸载，数据已保留。现在可以退出 OC，并把「应用程序」里的 OC 移到废纸篓。"
          : "已准备好卸载，数据已保留。现在可以关闭 OC 并在系统设置中移除这个应用。", error: false });
      }} />
    </details>
  </details> : null;

  const target = joinTarget ? addressOf(joinTarget) : null;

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
      {stage === "choose" ? <StepIndicator current={0} compact={!showJoin} /> : null}
      {stage === "finish" && chained ? <StepIndicator current={1} /> : null}
      {stage === "agent" ? <StepIndicator current={2} /> : null}

      {feedback ? <div id="feedback" className="oc-connection__feedback" role="status" aria-live="polite" data-error={feedback.error}>
        {feedback.message}
        {feedback.error ? <div className="actions">
          <button className="quiet" type="button" disabled={busy} onClick={() => { const connection = operationHost(host); void operation("正在重新检查", () => connection.server.invoke(configured ? "status" : "doctor")).then(() => refreshAccess(connection)); }}>重试</button>
          <button className="quiet" type="button" onClick={() => copy(diagnostics, "诊断信息已复制，可以发给我们的支持人员。")}>复制诊断信息</button>
        </div> : null}
      </div> : null}

      {stage === "choose" && !showJoin ? <section className="oc-connection__choose" aria-labelledby="choose-title">
        <h1 id="choose-title" className="oc-visually-hidden">在这台电脑上启动 OC，还是连接我已有的 OC</h1>
        <div className="oc-connection__ripples" data-chosen={choice ?? undefined}>
          <button id="create-submit" className="oc-connection__ripple" type="button" disabled={busy} data-chosen={choice === "local" || undefined}
            onClick={() => { void start(); }}>
            <strong>本地启动</strong><span>在这台电脑上运行</span>
          </button>
          <button id="choose-join" className="oc-connection__ripple" type="button" disabled={busy}
            onClick={() => setShowJoin(true)}>
            <strong>连接我的 OC</strong><span>连接到已有的 OC</span>
          </button>
        </div>
      </section> : null}

      {stage === "choose" && showJoin ? <section aria-label="连接我的 OC">
        <h1>连接我的 OC</h1>
        {target ? <div id="join-confirm" className="step">
          <h2>连接到这个 OC？</h2>
          <p className="oc-connection__target"><strong id="join-target">{target.host}</strong><small>{target.origin}</small></p>
          <p>连接后，浏览器会请你允许这台电脑。只连接你自己的、或你信任的 OC。</p>
          <div className="actions">
            <button id="join-confirm-submit" type="button" data-diagnostic-action="连接" disabled={busy} onClick={() => { void connectTo(target.origin); }}>连接</button>
            <button className="quiet" type="button" disabled={busy} onClick={() => setJoinTarget("")}>换一个</button>
          </div>
        </div> : <>
          <div className="step">
            <h2>从我的账户选择</h2>
            <p>在浏览器里打开你的 OC 账户，选一个装在服务器上的 OC。选好后会自动回到这里，再请你允许这台电脑连接。</p>
            <div className="actions">
              <button id="choose-from-account" className="oc-connection__primary" type="button" disabled={busy} onClick={() => { void chooseFromAccount(); }}>从我的账户选择</button>
            </div>
            <p id="account-note" role="status" aria-live="polite">{accountNote}</p>
          </div>
          <details id="join-address">
            <summary>输入一个 OC 地址</summary>
            <form onSubmit={submitAddress}>
              <label>OC 地址<input id="endpoint" name="endpoint" type="url" required placeholder="https://oc.example.com" autoComplete="url" spellCheck={false} /></label>
              <p>粘贴那台服务器上 OC 的地址即可，不需要密码。连接后会在浏览器里请你允许这台电脑。</p>
              <div className="actions">
                <button type="submit" data-diagnostic-action="连接" disabled={busy}>连接</button>
              </div>
            </form>
          </details>
        </>}
        <div className="actions">
          <button className="quiet" type="button" disabled={busy} onClick={() => { setShowJoin(false); setJoinTarget(""); setAccountNote(""); }}>返回</button>
        </div>
      </section> : null}

      {stage === "finish" ? <section>
        <h1>{chained ? "在浏览器里确认" : local ? "你的 OC 已在这台电脑上运行。" : "已找到你的 OC。"}</h1>
        {chained ? <p>{local ? "OC 已经在这台电脑上运行。" : "已经找到这个 OC。"}浏览器会自己打开，你只需要在里面确认；完成后这里会自己继续。</p>
          : <p>还差在浏览器里确认{ownerPending ? "两" : "一"}步，这台电脑才能使用这个 OC。</p>}
        {accessSteps}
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
          setShowJoin(false); setJoinTarget("");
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

  if (!host.updates || !["win32", "darwin"].includes(host.platform)) return null;

  async function act(task: () => Promise<UpdateState>) {
    if (!host.updates || working) return;
    setWorking(true);
    try { setUpdate(await task()); } catch { /* The native state contains the safe user-facing error. */ }
    finally { setWorking(false); }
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
      {update?.lastUpdate?.status === "interrupted" ? <p className="oc-connection__error">
        上次升级被打断（例如注销或关机），OC 已放回 {update.lastUpdate.rollbackVersion}，可以重新升级。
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
      {update?.error ? <p className="oc-connection__error">{update.error}</p> : null}
      {update?.notice ? <p>{update.notice}</p> : null}
      {phase === "available" || phase === "downloading" || phase === "downloaded" ? <>
        <h2>OC {update?.availableVersion}</h2>
        <ul>{update?.releaseNotes.map((note) => <li key={note}>{note}</li>)}</ul>
      </> : null}
      {phase === "checking" ? <p>正在检查官网版本…</p> : null}
      {phase === "up-to-date" ? <p className="oc-connection__success">已是最新版本。</p> : null}
      {update?.rollbackReady
        ? <p className="oc-connection__success">当前版本已建立安全回滚基线。</p> : null}
      {update?.rollbackIssue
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
