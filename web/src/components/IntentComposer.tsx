import { useEffect, useRef, useState } from "react";
import { submitIntent, type IntentDraft } from "../api";

/**
 * 意图撰写器 —— 公网面板**唯一被允许的"写"**(ADR-0063 裁决 D/E:只 team + memory,
 * 且写的是**提案**不是真相)。在此之前 `submitIntent()` 在 api.ts 里躺着没有任何入口,
 * 于是双向 bus 这条一等需求在产品面上等于不存在,面板退化成只读监控墙。
 *
 * 产品语义必须写在人眼前:提交 ≠ 生效。私域 applier pull 下去、过白名单、经既有写入路径
 * 应用之后,顶栏的"意图 N 已提交 · M 已应用"才会翻。这条延迟不藏,藏了创始人会以为写丢了。
 */

/** 与 `contract/intent.ts` 的 MAX_CONTENT 对齐(权威在私域 dumper/intents.py)。 */
const MAX_CONTENT = 20000;

export interface ComposerDraft {
  target: IntentDraft["target"];
  slug?: string;
  title?: string;
  content?: string;
}

export function IntentComposer({
  open,
  draft,
  projects,
  onClose,
}: {
  open: boolean;
  draft: ComposerDraft | null;
  projects: { slug: string; title: string }[];
  onClose: () => void;
}) {
  const [target, setTarget] = useState<IntentDraft["target"]>("memory");
  const [slug, setSlug] = useState("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [state, setState] = useState<
    { kind: "idle" } | { kind: "sending" } | { kind: "sent"; id: string } | { kind: "error"; message: string }
  >({ kind: "idle" });

  const contentRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!open) return;
    // 每次召唤都从 draft 重置:残留上一条结论最容易写串项目
    setTarget(draft?.target ?? "memory");
    setSlug(draft?.slug ?? projects[0]?.slug ?? "");
    setTitle(draft?.title ?? "");
    setContent(draft?.content ?? "");
    setState({ kind: "idle" });
    contentRef.current?.focus();
  }, [open, draft, projects]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  // memory 走逐项目记忆,没有 slug 就没有落点;team 落推荐台账,不需要 slug
  const needsSlug = target === "memory";
  const ready = content.trim().length > 0 && (!needsSlug || slug.length > 0) && state.kind !== "sending";

  async function send() {
    setState({ kind: "sending" });
    try {
      const res = await submitIntent({
        target,
        content: content.trim(),
        slug: needsSlug ? slug : undefined,
        title: title.trim() || undefined,
      });
      setState({ kind: "sent", id: res.id });
    } catch (e) {
      setState({ kind: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }

  return (
    <div
      className="fixed inset-0 grid place-items-start justify-center pt-[78px]"
      style={{ background: "rgba(0,0,0,.42)" }}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="记一条到大脑"
        className="w-[min(640px,calc(100vw-28px))] overflow-hidden rounded-xl border"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", boxShadow: "0 30px 80px -40px rgba(0,0,0,.8)" }}
      >
        <div className="flex items-center justify-between gap-3 border-b px-4 py-3" style={{ borderColor: "var(--line)" }}>
          <strong style={{ color: "var(--ink)" }}>记一条到大脑</strong>
          <kbd className="mono rounded-[5px] border px-1.5 py-0.5 text-[11px]" style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}>
            Esc
          </kbd>
        </div>

        <div className="grid gap-3 px-4 pt-3 pb-4">
          {state.kind === "sent" ? (
            <div className="grid gap-2">
              <p className="m-0" style={{ color: "var(--ok)" }}>
                已提交 · <span className="mono text-xs">{state.id}</span>
              </p>
              <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
                这是<b>提案</b>,不是真相:私域拉下去、过白名单、经既有写入路径应用之后,
                顶栏的"意图 · 已应用"才会 +1。通常在下一轮同步(10 分钟)之内。
              </p>
              <button
                type="button"
                onClick={onClose}
                className="w-fit rounded-lg border px-2.5 py-1.5 text-xs"
                style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
              >
                知道了
              </button>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { key: "memory", label: "项目记忆" },
                    { key: "team", label: "团队" },
                  ] as const
                ).map((t) => {
                  const active = target === t.key;
                  return (
                    <button
                      key={t.key}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setTarget(t.key)}
                      className="h-[30px] rounded-full border px-2.5 text-xs"
                      style={{
                        borderColor: active ? "var(--accent-dim)" : "var(--line2)",
                        background: active ? "var(--accent-ghost)" : "var(--panel2)",
                        color: active ? "var(--ink)" : "var(--ink-dim)",
                      }}
                    >
                      {t.label}
                    </button>
                  );
                })}

                {needsSlug && (
                  <select
                    value={slug}
                    onChange={(e) => setSlug(e.target.value)}
                    aria-label="写到哪个项目的记忆"
                    className="mono h-[30px] rounded-lg border px-2 text-xs"
                    style={{ borderColor: "var(--line2)", background: "var(--panel2)", color: "var(--ink-dim)" }}
                  >
                    {projects.map((p) => (
                      <option key={p.slug} value={p.slug}>
                        {p.slug}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="标题(可选)"
                aria-label="标题"
                className="rounded-lg border px-2.5 py-2 outline-none"
                style={{ borderColor: "var(--line2)", background: "var(--panel2)", color: "var(--ink)" }}
              />

              <textarea
                ref={contentRef}
                value={content}
                onChange={(e) => setContent(e.target.value.slice(0, MAX_CONTENT))}
                rows={6}
                placeholder="结论 / 决定 / 教训 —— 会改变未来决策的那一句,而不是流水账"
                aria-label="正文"
                className="resize-y rounded-lg border px-2.5 py-2 outline-none"
                style={{ borderColor: "var(--line2)", background: "var(--panel2)", color: "var(--ink)" }}
              />

              {state.kind === "error" && (
                <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>
                  {state.message}
                </p>
              )}

              <div className="flex items-center justify-between gap-3">
                <small style={{ color: "var(--muted)" }}>公网写提案,私域校验后才生效</small>
                <button
                  type="button"
                  disabled={!ready}
                  onClick={() => void send()}
                  className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-40"
                >
                  {state.kind === "sending" ? "提交中…" : "提交意图"}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
