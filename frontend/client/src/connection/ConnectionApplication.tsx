import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import type { AuthState, ConnectionState, NativeHost, RuntimeResult, ServerCompatibility } from "../native";
import "./connection.css";

/**
 * The client's own connection screen: choose to host the primary OC on this
 * computer or connect to an existing one, sign this device in, and manage the
 * local server. Business work happens in the Workspace once all three are ready.
 */

const PHASE_NAMES: Record<string, string> = {
  unconfigured: "尚未连接", ready: "可达", offline: "暂不可达", stopped: "已停止",
  "authorization-required": "待身份设置", error: "需要处理",
};

const AUTH_ERRORS: Record<string, string> = {
  keychain_unavailable: "系统钥匙串不可用，无法安全保存登录状态。",
};

type Choice = "create" | "join" | null;

interface Feedback { readonly message: string; readonly error: boolean }

function stateOf(result: RuntimeResult | ConnectionState | null | undefined): ConnectionState | null {
  if (!result) return null;
  const candidate = (result as RuntimeResult).state ?? result;
  return candidate && typeof candidate === "object" && "phase" in candidate ? candidate as ConnectionState : null;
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
  const [choice, setChoice] = useState<Choice>(prefilledEndpoint ? "join" : null);
  const [hostReady, setHostReady] = useState(false);
  const [copyNote, setCopyNote] = useState("");
  const busyRef = useRef(false);

  const render = useCallback((result: RuntimeResult) => {
    if (typeof result.doctor?.host_ready === "boolean") setHostReady(result.doctor.host_ready);
    const next = stateOf(result);
    if (next) setState(next);
    setDiagnostics(JSON.stringify(result, null, 2));
  }, []);

  const operation = useCallback(async (label: string, task: () => Promise<RuntimeResult | null | void>) => {
    if (busyRef.current) return null;
    busyRef.current = true;
    setBusy(true);
    setFeedback({ message: `${label}…`, error: false });
    try {
      const result = await task();
      if (result) render(result);
      if (result && result.doctor?.host_ready === false) {
        const failures = (result.doctor.checks ?? []).filter((check) => check.status === "fail")
          .map((check) => `${check.summary}${check.remediation ? `\n${check.remediation}` : ""}`);
        setFeedback({ message: `${label}：尚不满足主脑运行条件。\n${failures.join("\n") || (result.doctor.failures ?? []).join("、")}`, error: true });
      } else setFeedback({ message: `${label}：已收到结果，请以当前状态为准。`, error: false });
      return result ?? null;
    } catch (error) {
      let message = error instanceof Error ? error.message : "操作失败，结果尚未确认。";
      try { render(await host.server.invoke("status")); }
      catch (stateError) { message += `\n状态复核未成功：${stateError instanceof Error ? stateError.message : String(stateError)}`; }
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
      let result = await operation("读取 OC 状态", () => host.server.invoke("status"));
      let current = stateOf(result);
      if (current?.mode === "create" && current.phase === "stopped" && current.local?.installed) {
        result = await operation("启动主 OC", () => host.server.invoke("start"));
        current = stateOf(result);
      }
      await refreshAccess();
    })();
    return () => { offState(); offAuth(); };
  }, [host, operation, refreshAccess]);

  const configured = Boolean(state?.mode);
  const reachable = state?.phase === "ready";
  const signedIn = auth?.phase === "signed_in";
  const workspaceReady = configured && reachable && signedIn && compatibility?.compatible === true;
  const ownerPending = state?.mode === "create" && state.phase === "authorization-required";
  const verificationUrl = ownerPending ? state?.authorization?.verificationUrl ?? null : null;
  const guideUrl = state?.endpoint ? `${state.endpoint}/setup` : null;
  const agentPrompt = guideUrl
    ? `请按照 ${guideUrl} 的接入指引，把当前 Agent 接入我的 OC。请先说明安装和后台执行范围，经我确认后执行；不要创建另一份主脑。`
    : "";

  const enterWorkspace = () => { window.location.assign("/cockpit"); };

  useEffect(() => {
    // At application start, go straight to the Workspace when this computer is
    // already connected, signed in and compatible with the server.
    if (autoEnter.current && workspaceReady) { autoEnter.current = false; enterWorkspace(); }
    else if (autoEnter.current && state && auth && compatibility) autoEnter.current = false;
  }, [workspaceReady, state, auth, compatibility]);

  async function signIn() {
    setFeedback({ message: "已在系统浏览器中打开登录页；确认后会自动返回。", error: false });
    try {
      const next = await host.auth.signIn();
      setAuth(next);
      await refreshAccess();
      setFeedback({ message: "这台设备已登录 OC。", error: false });
    } catch (error) {
      setFeedback({ message: error instanceof Error ? error.message : "登录未完成。", error: true });
      await refreshAccess();
    }
  }

  async function submitJoin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const endpoint = String(new FormData(event.currentTarget).get("endpoint") ?? "").trim();
    await operation("连接已有 OC", () => host.server.invoke("connect-view", { endpoint, confirmed: true }));
    await refreshAccess();
  }

  async function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hostReady) { setFeedback({ message: "请先检查主脑运行条件。", error: true }); return; }
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const input: Record<string, unknown> = { confirmed: form.get("consent") === "on" };
    if (text("releaseUrl")) input.releaseUrl = text("releaseUrl");
    if (text("releaseArchive")) input.releaseArchive = text("releaseArchive");
    if (text("configFile")) input.configFile = text("configFile");
    else input.modelProvider = {
      provider: "openai-compatible", endpoint: text("indexEndpoint"), api_key: String(form.get("indexKey") ?? ""),
      model: text("indexModel"), dimension: Number(form.get("indexDimension")),
    };
    if (!input.configFile && text("officialHome")) input.officialHome = text("officialHome");
    const keyField = event.currentTarget.elements.namedItem("indexKey");
    try { await operation("启动主 OC", () => host.server.invoke("create", input)); }
    finally { if (keyField instanceof HTMLInputElement) keyField.value = ""; }
    await refreshAccess();
  }

  async function pickFile(kind: "releaseArchive" | "configFile", target: HTMLInputElement | null) {
    const selected = await host.selectFile(kind);
    if (selected && target) target.value = selected;
  }

  const releaseArchiveRef = useRef<HTMLInputElement>(null);
  const configFileRef = useRef<HTMLInputElement>(null);

  return <div className="oc-connection" data-platform={host.platform}>
    <header className="oc-connection__header" data-connection-header>
      <button className="oc-connection__brand" type="button" aria-label="应用菜单" onClick={() => { void host.openMenu(); }}>
        <svg className="oc-connection__mark" viewBox="0 0 40 40" aria-hidden="true"><circle className="mark-core" cx="20" cy="20" r="7.5" /><path d="M20 2.8v7M20 30.2v7M2.8 20h7M30.2 20h7M7.8 7.8l4.9 4.9M27.3 27.3l4.9 4.9M32.2 7.8l-4.9 4.9M12.7 27.3l-4.9 4.9" /><circle className="mark-pulse" cx="32.2" cy="7.8" r="2" /></svg>
        <strong>OC</strong>
      </button>
      <p className="oc-connection__promise">你的上下文，持续相连。</p>
      <span className="oc-connection__summary">
        <span id="role-label">{state?.mode === "create" ? "主 OC · 本机" : state?.mode === "join" ? "连接已有 OC" : "尚未选择 OC"}</span>
        <small id="connection-location" title={state?.endpoint ?? ""}>{state?.endpoint ?? "选择主 OC"}</small>
      </span>
      <span id="phase" className="oc-connection__badge" data-phase={state?.phase ?? "checking"}>{PHASE_NAMES[state?.phase ?? ""] ?? "正在检查"}</span>
    </header>
    <main className="oc-connection__main">
      <header className="oc-connection__heading">
        <span className="eyebrow">连接与运行设置</span>
        <button className="quiet" type="button" disabled={busy}
          onClick={() => { void operation("重新检查", () => host.server.invoke(choice === "create" && !configured ? "doctor" : "status")).then(refreshAccess); }}>重新检查</button>
      </header>
      <section aria-label="当前 OC">
        <h1>{state?.mode === "create" ? "这台电脑承载你的主 OC。" : state?.mode === "join" ? "正在使用已有 OC。" : "启动自己的 OC，或连接已有 OC。"}</h1>
        <p>{state?.endpoint
          ? `${state.endpoint} · 这台电脑上的 OC 客户端通过该地址读取数据。`
          : "一套 OC 只有一台主机提供服务端；其余电脑上的客户端都连接到它。"}</p>
      </section>
      {feedback ? <div id="feedback" className="oc-connection__feedback" role="status" aria-live="polite" data-error={feedback.error}>{feedback.message}</div> : null}

      {!configured ? <section>
        <div className="choices" role="group" aria-label="选择使用方式">
          <button id="choose-create" className="choice" type="button" aria-pressed={choice === "create"} disabled={busy}
            onClick={() => { setChoice("create"); setHostReady(false); void operation("检查主脑运行条件", () => host.server.invoke("doctor")); }}>
            <strong>设为主（在本机启动 OC）</strong><span>这台电脑承载服务端与全部业务数据</span>
          </button>
          <button id="choose-join" className="choice" type="button" aria-pressed={choice === "join"} disabled={busy} onClick={() => setChoice("join")}>
            <strong>连接已有 OC</strong><span>连接到主机或服务器，不新建主脑</span>
          </button>
        </div>
        {choice === "join" ? <form onSubmit={(event) => { void submitJoin(event); }}>
          <h2>连接已有 OC</h2>
          <label>OC 地址<input id="endpoint" name="endpoint" type="url" required placeholder="https://oc.example.com" autoComplete="url" spellCheck={false} defaultValue={prefilledEndpoint} /></label>
          <p>粘贴主机或 Linux 服务器上的 OC 地址，不需要密码、API token 或配对码。连接后用这台电脑登录即可使用。</p>
          <button type="submit" disabled={busy}>连接</button>
        </form> : null}
        {choice === "create" ? <form onSubmit={(event) => { void submitCreate(event); }}>
          <h2>在这里启动主 OC</h2>
          <p>本机主脑复用可信 Personal 发行与安装流程，需要满足运行条件和签名验证。</p>
          <button className="secondary" type="button" disabled={busy} onClick={() => { void operation("检查主脑运行条件", () => host.server.invoke("doctor")); }}>检查主脑运行条件</button>
          <fieldset id="indexing-config" disabled={!hostReady || busy}>
            <legend>资料索引配置</legend>
            <p>只用于本机资料索引，不是 Agent 登录。密钥仅保存在本机私有配置。</p>
            <label>兼容 OpenAI 的嵌入服务地址<input id="index-endpoint" name="indexEndpoint" type="url" autoComplete="off" placeholder="https://…/v1" /></label>
            <label>服务 API 密钥<input id="index-key" name="indexKey" type="password" autoComplete="new-password" /></label>
            <label>嵌入模型名称<input id="index-model" name="indexModel" autoComplete="off" spellCheck={false} /></label>
            <label>向量维度<input id="index-dimension" name="indexDimension" type="number" min={1} step={1} placeholder="使用服务声明的维度" /></label>
            <details><summary>高级：账户入口</summary><label>官方账户入口<input name="officialHome" type="url" placeholder="安装包中的官方入口" autoComplete="off" /></label></details>
          </fieldset>
          <details>
            <summary>发行与配置（高级／开发预览）</summary>
            <p>生产包需要获批发行信息。缺少发行时不会以模拟安装冒充成功。</p>
            <label>签名发行地址<input name="releaseUrl" type="url" placeholder="https://…/personal-release.tar.gz" /></label>
            <label>或发行归档<span className="file-field"><input name="releaseArchive" ref={releaseArchiveRef} readOnly /><button type="button" onClick={() => { void pickFile("releaseArchive", releaseArchiveRef.current); }}>选择文件</button></span></label>
            <label>私有主脑配置<span className="file-field"><input name="configFile" ref={configFileRef} readOnly /><button type="button" onClick={() => { void pickFile("configFile", configFileRef.current); }}>选择文件</button></span></label>
          </details>
          <label className="consent"><input id="create-consent" name="consent" type="checkbox" required disabled={!hostReady || busy} />我确认在本机建立主脑并启动服务；这不会自动接入或控制 Agent。</label>
          <button id="create-submit" type="submit" disabled={!hostReady || busy}>启动主 OC</button>
        </form> : null}
      </section> : <section>
        {ownerPending ? <section id="authorization-step" className="step">
          <h2>完成主 OC 的首次身份设置</h2>
          <p>认领主脑并设置 Owner；这是业务身份，不是 Agent 安装。</p>
          <div className="actions">
            <button id="owner-continue" className="secondary" type="button" disabled={busy} onClick={() => { void operation("继续首次身份设置", () => host.server.invoke("owner-continue", { confirmed: true })); }}>发起／继续首次身份设置</button>
            {verificationUrl ? <button className="secondary" type="button" disabled={busy} onClick={() => { void host.openExternal(verificationUrl); }}>打开主脑认领页面</button> : null}
          </div>
        </section> : null}

        <section className="step" aria-label="这台设备的登录">
          <h2>这台电脑的登录</h2>
          {signedIn ? <p>已登录{auth?.account ? `：${auth.account}` : ""}。这台设备的登录可在"成员与凭证"中单独吊销。</p>
            : auth?.phase === "waiting" ? <p>已在系统浏览器中打开登录页；确认后会自动返回。</p>
              : <p>连接后需要用你的 OC 账户登录这台电脑。登录在系统浏览器中完成，凭证只保存在这台电脑的钥匙串。</p>}
          {auth?.error ? <p className="oc-connection__error">{AUTH_ERRORS[auth.error] ?? auth.error}</p> : null}
          {compatibility && !compatibility.compatible ? <p className="oc-connection__error">
            {compatibility.reason === "unsupported_api_contract" ? "该 OC 服务端版本与此客户端不兼容，请升级客户端或服务端。" : "尚未确认 OC 服务端版本。"}
          </p> : null}
          <div className="actions">
            {!signedIn ? <button id="sign-in" type="button" disabled={busy || !reachable || auth?.phase === "waiting"} onClick={() => { void signIn(); }}>登录这台电脑</button> : null}
            {auth?.phase === "waiting" ? <button className="quiet" type="button" onClick={() => { void host.auth.cancel().then(setAuth); }}>取消登录</button> : null}
            {signedIn ? <button className="quiet" type="button" disabled={busy}
              onClick={() => { if (window.confirm("退出这台电脑的登录？服务端数据与其他设备不受影响。")) void host.auth.signOut().then(setAuth); }}>退出登录</button> : null}
          </div>
        </section>

        <div className="actions">
          <button id="enter-workspace" type="button" disabled={!workspaceReady || busy} onClick={enterWorkspace}>进入工作区</button>
          {state?.mode === "create" ? <button className="secondary" type="button" disabled={busy} onClick={() => { void operation("启动主 OC", () => host.server.invoke("start")); }}>启动主 OC</button> : null}
          {state?.mode === "create" ? <button className="quiet" type="button" disabled={busy}
            onClick={() => { if (window.confirm("停止后，连接到这台主机的设备将暂时不可达。项目不会删除，独立 Agent 组件不会停止。")) void operation("停止主 OC", () => host.server.invoke("stop")); }}>停止主 OC</button> : null}
          <button id="disconnect" className="quiet" type="button" disabled={busy}
            onClick={() => { if (window.confirm("断开当前 OC？主脑数据与独立 Agent 接入组件将保留。")) void operation("断开 OC", () => host.server.invoke("disconnect-view", { confirmed: true })).then(refreshAccess); }}>断开当前 OC</button>
          <button className="quiet" type="button" onClick={() => { void host.openAccount(); }}>账户与套餐</button>
        </div>

        <section className="agent-instructions" aria-labelledby="agent-title">
          <span className="eyebrow">交给你的 Agent</span><h2 id="agent-title">让 Agent 按指引主动接入。</h2>
          <p>在目标机器上，把下面这句话发给已有 Agent。由它检查自己的环境、执行安装器并完成连接；OC 不主动扫描或安装 Agent。</p>
          <pre id="agent-prompt">{agentPrompt}</pre>
          <div className="actions">
            <button className="secondary" type="button" disabled={!guideUrl}
              onClick={() => { void navigator.clipboard.writeText(agentPrompt).then(() => setCopyNote("已复制。把它交给目标机器上的 Agent 执行。"), () => setCopyNote("复制被阻止，请手动选择并复制上方指引。")); }}>复制接入指引</button>
            <button className="quiet" type="button" disabled={!guideUrl} onClick={() => { if (guideUrl) void host.openExternal(guideUrl); }}>查看完整指引</button>
          </div>
          <p role="status" aria-live="polite">{copyNote}</p>
        </section>

        <details className="step"><summary>卸载应用前</summary>
          <p>{state?.execution?.owned || state?.execution?.enabled
            ? "旧版桌面曾认领执行组件。准备卸载会验证并停止这些旧版认领组件；未知或非本应用拥有的组件与全部项目数据保持不变。"
            : "连接态只清理桌面选择；独立 Agent 接入组件由其自己的退出流程管理。主 OC 数据始终保留。"}</p>
          <UninstallControl busy={busy} onPrepare={async (confirmed) => {
            const result = await operation("准备卸载", () => host.server.invoke("prepare-uninstall", { confirmed }));
            if (result?.safeToUninstall) setFeedback({ message: "卸载准备完成，数据已保留。可以关闭 OC 并通过系统移除应用。", error: false });
          }} />
        </details>
      </section>}
      <details><summary>状态与诊断</summary><pre id="diagnostics">{diagnostics}</pre></details>
      <footer>连接中断不会创建第二个主脑 · 每台设备的登录可单独吊销</footer>
    </main>
  </div>;
}

function UninstallControl({ busy, onPrepare }: { busy: boolean; onPrepare: (confirmed: boolean) => Promise<void> }) {
  const [confirmed, setConfirmed] = useState(false);
  return <>
    <label className="consent"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />我确认按当前角色准备卸载并保留数据。</label>
    <button className="danger" type="button" disabled={busy} onClick={() => { void onPrepare(confirmed); }}>准备卸载</button>
  </>;
}
