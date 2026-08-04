import { useState, type FormEvent } from "react";
import { ApiError, activate, login, type PrincipalInfo } from "../api";

/**
 * 登录页 —— 面板的第一道门(早期防护)。
 *
 * 它刻意长得**不像面板**:整屏、居中、只有两个框。这不是审美偏好 ——
 * 面板的规矩是"一眼可决",而没登录时屏幕上一条可决的内容都没有;
 * 这时候摆骨架屏或半个甲板,只会让人误以为数据在加载。门就该看起来是门。
 */
export function Login({ onDone }: { onDone: (result: { user: string | null; principal: PrincipalInfo }) => void }) {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /**
   * 激活模式(实施计划 W0)。
   *
   * ★ 与登录**同一屏、切换而非并列** —— 新人拿到的只是一句"打开座舱、用这个码激活",
   *   他不该先在两个入口之间做选择。而老用户永远不会切到这一档,代价为零。
   *
   * 也刻意**不做成独立路由**:独立 URL 意味着那个 URL 会被转发、被收藏、被搜索引擎抓,
   *   而它是一次性的东西。切换态没有这些问题。
   */
  const [mode, setMode] = useState<"login" | "activate">("login");
  const [code, setCode] = useState("");
  const [confirm, setConfirm] = useState("");

  const activating = mode === "activate";

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (activating) {
        if (password !== confirm) {
          setError("两次输入的密码不一致");
          return;
        }
        if (password.length < 8) {
          setError("密码至少 8 位");
          return;
        }
        const result = await activate(code.trim(), password);
        onDone({ user: result.user, principal: result.principal });
        return;
      }
      const result = await login(user, password);
      onDone({ user: result.user, principal: result.principal });
    } catch (err) {
      setError(describe(err, activating));
      // 失败就清密码框:下一次是重新输,不是在错的东西上改一个字符。
      setPassword("");
      setConfirm("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center p-6">
      <form
        onSubmit={submit}
        className="grid w-[min(360px,100%)] gap-3 rounded-[10px] border p-5"
        style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
      >
        <strong>oc-cockpit</strong>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          {activating
            ? "拿着邀请码来的?设一个自己的密码就进去了。"
            : "面板在公网上,先证明你是谁。"}
        </p>

        {activating ? (
          <>
            <Field label="邀请码" value={code} onChange={setCode} type="text" autoComplete="one-time-code" autoFocus />
            <Field label="设定密码(至少 8 位)" value={password} onChange={setPassword} type="password" autoComplete="new-password" />
            <Field label="再输一次" value={confirm} onChange={setConfirm} type="password" autoComplete="new-password" />
          </>
        ) : (
          <>
            <Field label="用户名" value={user} onChange={setUser} type="text" autoComplete="username" autoFocus />
            <Field
              label="密码"
              value={password}
              onChange={setPassword}
              type="password"
              autoComplete="current-password"
            />
          </>
        )}

        {error && (
          <p className="m-0 text-xs" style={{ color: "var(--crit)" }} role="alert">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy || (activating ? !code || !password || !confirm : !user || !password)}
          className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-50"
        >
          {busy ? (activating ? "激活中…" : "验证中…") : activating ? "激活并进入" : "进入"}
        </button>

        <button
          type="button"
          onClick={() => {
            setMode(activating ? "login" : "activate");
            setError(null);
            setPassword("");
            setConfirm("");
          }}
          className="m-0 border-0 bg-transparent p-0 text-left text-xs underline"
          style={{ color: "var(--muted)", cursor: "pointer" }}
        >
          {activating ? "← 我已经有账号了,去登录" : "我有一个邀请码 →"}
        </button>
      </form>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  type,
  autoComplete,
  autoFocus,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type: "text" | "password";
  autoComplete: string;
  autoFocus?: boolean;
}) {
  return (
    <label className="grid gap-1 text-xs" style={{ color: "var(--muted)" }}>
      {label}
      <input
        type={type}
        value={value}
        autoComplete={autoComplete}
        autoFocus={autoFocus}
        onChange={(e) => onChange(e.target.value)}
        className="min-h-[31px] rounded-lg border px-[9px] text-xs outline-none"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink)" }}
      />
    </label>
  );
}

function describe(e: unknown, activating = false): string {
  if (!(e instanceof ApiError)) return e instanceof Error ? e.message : String(e);
  // 激活失败时私域已经把「错码 / 过期 / 已用过」收敛成同一个 invalid_invite
  // (不给存在性 oracle),所以这里也只能给一句话 —— 三种情况的补救动作恰好相同:
  // 找发码的人要一张新的。
  if (activating) {
    if (e.status === 400) return "邀请码无效、已过期或已被使用 —— 找发码的人要一张新的";
    if (e.status === 503) return "私域大脑连不上,稍后再试";
  }
  if (e.status === 401) return "用户名或密码不对";
  if (e.status === 429) return typeof e.detail === "string" ? e.detail : "尝试过于频繁,稍后再试";
  if (e.status === 0) return "连不上面板服务 —— 确认 api 服务是否在跑";
  return typeof e.detail === "string" ? e.detail : e.message;
}
