import { useEffect, useState, type FormEvent } from "react";
import { ApiError, activate, login, type PrincipalInfo } from "../api";

/**
 * The login page, the panel's first gate.
 *
 * Deliberately does not look like the panel: full screen, centered, just
 * two fields. Not an aesthetic choice — the panel's own rule is decidable
 * at a glance, and before login there is nothing decidable on screen at
 * all. A skeleton screen or a half-rendered deck here would only make it
 * look like data is loading. A gate should look like a gate.
 */
export function Login({ onDone }: { onDone: (result: { user: string | null; principal: PrincipalInfo }) => void }) {
  const [initialInvite] = useState(inviteFromFragment);
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /**
   * Activation mode.
   *
   * Toggled on the same screen as login, not shown alongside it — a new
   * person is only ever told "open the cockpit, activate with this code,"
   * and shouldn't have to choose between two entry points first. An
   * existing user never toggles into this mode at all, at zero cost.
   *
   * Deliberately not a separate route either: a distinct URL means it
   * could be forwarded, bookmarked, or indexed, and this is meant to be
   * one-time-use. A toggled state has none of those problems.
   */
  const [mode, setMode] = useState<"login" | "activate">(initialInvite ? "activate" : "login");
  const [code, setCode] = useState(initialInvite);
  const [confirm, setConfirm] = useState("");

  useEffect(() => {
    if (!initialInvite) return;
    // Fragments are never sent to the server or Referer. Remove it from the
    // address bar once copied into component state so screenshots/history do
    // not keep the one-time secret around.
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
  }, [initialInvite]);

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
      // clears the password field on failure — the next attempt is
      // retyping from scratch, not editing one character on top of
      // something wrong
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

function inviteFromFragment(): string {
  if (!window.location.hash.startsWith("#invite=")) return "";
  return new URLSearchParams(window.location.hash.slice(1)).get("invite")?.trim() ?? "";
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
  // on activation failure, the private side has already collapsed wrong
  // code, expired, and already-used into one response to avoid an
  // existence oracle, so this can only show one message too — the remedy
  // is identical in all three cases: ask whoever issued the code for a new one
  if (activating) {
    if (e.status === 400) return "邀请码无效、已过期或已被使用 —— 找发码的人要一张新的";
    if (e.status === 503) return "私域大脑连不上,稍后再试";
  }
  if (e.status === 401) return "用户名或密码不对";
  if (e.status === 429) return typeof e.detail === "string" ? e.detail : "尝试过于频繁,稍后再试";
  if (e.status === 0) return "连不上面板服务 —— 确认 api 服务是否在跑";
  return typeof e.detail === "string" ? e.detail : e.message;
}
