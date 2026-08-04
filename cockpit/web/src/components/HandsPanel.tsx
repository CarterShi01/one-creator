import { useEffect, useState } from "react";
import { fetchHands, issueHand, revokeHand, type HandRecord } from "../api";

/**
 * 「我的手」—— 把一台机器接进 OC 的完整入口(实施计划 W4)。
 *
 * ## 它替掉了什么
 *
 * 原来接一台机器要创始人 ssh 进核心机跑
 * `python brain-mcp/gate/admission.py generate <label>`,再把 token 带外发过去 ——
 * 而那把 token **不属于任何人**,做的事也就归不到任何人。
 *
 * ## 一次性明文的处理
 *
 * `install_command` 里内嵌的 token **只在签发那一次的响应里存在**,私域也复现不出来
 * (同 `admission.py::generate()` 的纪律)。所以这里:
 *  · 签发后把命令**留在屏幕上**,不自动收起 —— 收起 = 用户还没复制就没了;
 *  · 明确写"关掉就没了",不让人以为待会儿还能回来看;
 *  · 列表里**永不**显示 token(接口本来也不返回)。
 *
 * ## 为什么撤销要说"最多 60 秒"
 *
 * 公网网关缓存准入清单 60s(`cockpit/shared/admission.ts` 的 CACHE_MS)。
 * 不说的话,人会在点完撤销后立刻去试、发现还能用,进而怀疑撤销没生效 ——
 * 一个如实的数字比一句"已撤销"有用。
 */
export function HandsPanel() {
  const [hands, setHands] = useState<HandRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [engine, setEngine] = useState("cc");
  const [busy, setBusy] = useState(false);
  /** 刚签发出来的装机命令。**不自动清** —— 见文件头。 */
  const [minted, setMinted] = useState<{ label: string; command: string } | null>(null);
  const [copied, setCopied] = useState(false);

  async function reload() {
    try {
      setHands((await fetchHands()).hands);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  async function submit() {
    if (!label.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const out = await issueHand(label.trim(), engine);
      setMinted({ label: out.label, command: out.install_command });
      setCopied(false);
      setLabel("");
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function drop(name: string) {
    // 撤销是不可逆的(要回来只能重新签一把),所以要一次确认。
    if (!window.confirm(`撤销「${name}」?这台机器将无法再连 OC,且旧 token 不可恢复。`)) return;
    setBusy(true);
    try {
      await revokeHand(name);
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const live = (hands ?? []).filter((h) => !h.revoked);

  return (
    <section className="grid gap-3">
      <header className="grid gap-1">
        <strong className="text-sm">我的手</strong>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          每台机器一把钥匙。它做的事都算在你名下 —— 别人的活不会派到你这里,你的也不会派给别人。
        </p>
      </header>

      {error && (
        <p className="m-0 text-xs" style={{ color: "var(--crit)" }} role="alert">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1 text-xs" style={{ color: "var(--muted)" }}>
          机器名
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="mac-air"
            className="min-h-[31px] rounded-lg border px-[9px] text-xs outline-none"
            style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink)" }}
          />
        </label>
        <label className="grid gap-1 text-xs" style={{ color: "var(--muted)" }}>
          引擎
          <select
            value={engine}
            onChange={(e) => setEngine(e.target.value)}
            className="min-h-[31px] rounded-lg border px-[9px] text-xs outline-none"
            style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink)" }}
          >
            <option value="cc">Claude Code</option>
            <option value="codex">Codex</option>
            <option value="other">其它</option>
          </select>
        </label>
        <button
          type="button"
          onClick={() => void submit()}
          disabled={busy || !label.trim()}
          className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-50"
        >
          添加一台机器
        </button>
      </div>

      {minted && (
        <div
          className="grid gap-2 rounded-[10px] border p-3"
          style={{ borderColor: "var(--warn)", background: "var(--panel2)" }}
          role="alert"
        >
          <strong className="text-xs">在「{minted.label}」上粘贴执行:</strong>
          <code
            className="overflow-x-auto rounded-lg border p-2 text-[11px]"
            style={{ borderColor: "var(--line2)", background: "var(--panel)" }}
          >
            {minted.command}
          </code>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="min-h-[27px] rounded-lg border px-[9px] text-xs"
              style={{ borderColor: "var(--line2)" }}
              onClick={() => {
                void navigator.clipboard?.writeText(minted.command);
                setCopied(true);
              }}
            >
              {copied ? "已复制" : "复制"}
            </button>
            <span className="text-[11px]" style={{ color: "var(--warn)" }}>
              ⚠ 这段只显示这一次。关掉就没了 —— 私域也复现不出来,只能重新签发一把。
            </span>
          </div>
        </div>
      )}

      {hands === null ? (
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>读取中…</p>
      ) : live.length === 0 ? (
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          还没有接入任何机器。
        </p>
      ) : (
        <table className="w-full text-xs">
          <thead>
            <tr style={{ color: "var(--muted)" }}>
              <th className="text-left font-normal">机器</th>
              <th className="text-left font-normal">引擎</th>
              <th className="text-left font-normal">最后活跃</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {live.map((h) => (
              <tr key={h.label}>
                <td className="py-1">{h.label}</td>
                <td className="py-1" style={{ color: "var(--muted)" }}>{h.engine || "—"}</td>
                <td className="py-1" style={{ color: "var(--muted)" }}>
                  {/* 从没连过 ≠ 很久没连:前者多半是装机命令没跑成,后者只是闲着。 */}
                  {h.last_seen ?? "从未连接"}
                </td>
                <td className="py-1 text-right">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void drop(h.label)}
                    className="min-h-[24px] rounded-lg border px-[8px] text-[11px] disabled:opacity-50"
                    style={{ borderColor: "var(--line2)", color: "var(--crit)" }}
                  >
                    撤销
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
        撤销后**最多 60 秒**完全失效 —— 公网网关按这个周期刷新准入清单。
      </p>
    </section>
  );
}
