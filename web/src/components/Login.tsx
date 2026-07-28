import { useState, type FormEvent } from "react";
import { ApiError, login, type PrincipalInfo } from "../api";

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

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await login(user, password);
      onDone({ user: result.user, principal: result.principal });
    } catch (err) {
      setError(describe(err));
      setPassword(""); // 失败就清密码框:下一次是重新输,不是在错的东西上改一个字符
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
          面板在公网上,先证明你是谁。
        </p>

        <Field label="用户名" value={user} onChange={setUser} type="text" autoComplete="username" autoFocus />
        <Field
          label="密码"
          value={password}
          onChange={setPassword}
          type="password"
          autoComplete="current-password"
        />

        {error && (
          <p className="m-0 text-xs" style={{ color: "var(--crit)" }} role="alert">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy || !user || !password}
          className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-50"
        >
          {busy ? "验证中…" : "进入"}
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

function describe(e: unknown): string {
  if (!(e instanceof ApiError)) return e instanceof Error ? e.message : String(e);
  if (e.status === 401) return "用户名或密码不对";
  if (e.status === 429) return typeof e.detail === "string" ? e.detail : "尝试过于频繁,稍后再试";
  if (e.status === 0) return "连不上面板服务 —— 确认 api 服务是否在跑";
  return typeof e.detail === "string" ? e.detail : e.message;
}
