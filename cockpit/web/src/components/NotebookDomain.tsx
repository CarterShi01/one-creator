import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, FileText, Search } from "lucide-react";
import { ApiError, readNote } from "../api";
import type { CockpitSnapshot } from "../types";

/**
 * 「笔记」页 —— notebook 的**只读**浏览面(ADR 0090)。
 *
 * ## 它为什么存在
 *
 * cockpit 其余五域全是**当下与应然**(在跑什么 / 该在乎什么 / 刚发生什么),
 * 唯独没有「我过去想明白了什么」。而人需要回看的时刻,恰恰是**已经在座舱里干活的时候** ——
 * 切到 Obsidian 是一次上下文切换。
 *
 * 旧裁决(`action-plane.md §8.1`)说 notebook「没有自己的页面」,论据是
 * 「Obsidian 已是最佳编辑器」。ADR 0090 只推翻**前半句**:那句论证的是**编辑**,不是**浏览**;
 * 而 `recall_notebook` / `notebook_capture` 都是**给 agent 的接口**,没有一条覆盖「人打开看原文」。
 *
 * ## 三条不变量(改这个文件前先读)
 *
 * ① **只读。** 这里没有、也不该有编辑器。写走既有的 `notebook_capture`
 *    (bot 与行动面 `ActionDomain`),Obsidian 仍是唯一编辑器。
 * ② **正文不进快照。** 索引来自 `snapshot.notebook`(ADR 0062 恒 metadata-only),
 *    正文只在点开某一篇时经 `/api/notebook/read` 按需过一次。别为了"快"把正文塞进快照。
 * ③ **原文即产品。** 刻意用 `<pre>` 渲染 markdown 源码,**不做富文本** ——
 *    需求本身就是"直接查看原文";富文本编辑器恰恰是把原文藏起来的东西。
 *
 * 旧裁决的另一半「❌ 全量索引铺成列表页 —— 无界内容灌进有界带宽」**仍然成立**,
 * 所以这里靠**搜索 + 按目录分组 + 默认折叠**处理,而不是一次铺平。
 */
export function NotebookDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [active, setActive] = useState<string | null>(null);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // null = 源不可达,[] = 确认没有。两者都渲染空态,但文案不同 —— 见下方 `unreachable`。
  const unreachable = snapshot.notebook === null;
  const paths = useMemo(
    () => (snapshot.notebook ?? []).map((e) => String(e.name ?? "")).filter(Boolean),
    [snapshot.notebook],
  );

  // 目录分组。顶层目录就是 notebook 自己的分层(daily / knowledge / growth / …),
  // 不另发明一套分类。
  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const hit = q ? paths.filter((p) => p.toLowerCase().includes(q)) : paths;
    const by = new Map<string, string[]>();
    for (const p of hit) {
      const slash = p.indexOf("/");
      const dir = slash > 0 ? p.slice(0, slash) : "(根目录)";
      if (!by.has(dir)) by.set(dir, []);
      by.get(dir)!.push(p);
    }
    return [...by.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [paths, query]);

  // 搜索时自动展开命中的组 —— 否则搜到了还要再点一次,等于没搜。
  const expanded = query.trim() ? new Set(groups.map(([dir]) => dir)) : open;

  async function openNote(path: string) {
    setActive(path);
    setLoading(true);
    setError(null);
    setText(null);
    try {
      const res = await readNote(path);
      // 权威返回 {file, content}(notebook_tools.read),**不是 {text}** —— 别再改回去。
      setText(typeof res.content === "string" ? res.content : "(这一篇是空的)");
    } catch (e) {
      // 403 = 服务端的 founder-only 闸。这不是 bug,是边界 —— 如实说,别伪装成"加载失败"。
      setError(
        e instanceof ApiError
          ? e.status === 403
            ? "笔记正文只对创始人开放。"
            : `${e.status}:${e.detail || e.message}`
          : String(e),
      );
    } finally {
      setLoading(false);
    }
  }

  if (paths.length === 0) {
    return (
      <div className="oc-empty">
        <p>{unreachable ? "读不到笔记索引。" : "还没有笔记。"}</p>
        <p className="oc-muted">
          {unreachable
            ? "笔记源不可达(不是「没有笔记」)—— notebook 是独立 repo,物理在 ./notebook,先看快照里 sources.notebook 的探测结果。"
            : "notebook 里确实还没有 .md 文件。"}
        </p>
      </div>
    );
  }

  return (
    <div className="oc-notebook">
      <div className="oc-notebook-index">
        <label className="oc-notebook-search">
          <Search size={14} aria-hidden />
          <input
            type="search"
            value={query}
            placeholder={`搜索 ${paths.length} 篇…`}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="搜索笔记"
          />
        </label>

        {groups.length === 0 && <p className="oc-muted">没有匹配的笔记。</p>}

        {groups.map(([dir, items]) => {
          const isOpen = expanded.has(dir);
          return (
            <section key={dir} className="oc-notebook-group">
              <button
                type="button"
                className="oc-notebook-dir"
                aria-expanded={isOpen}
                onClick={() => {
                  const next = new Set(open);
                  if (next.has(dir)) next.delete(dir);
                  else next.add(dir);
                  setOpen(next);
                }}
              >
                {isOpen ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                <span>{dir}</span>
                <span className="oc-muted">{items.length}</span>
              </button>
              {isOpen && (
                <ul className="oc-notebook-list">
                  {items.map((p) => (
                    <li key={p}>
                      <button
                        type="button"
                        className={p === active ? "oc-notebook-item is-active" : "oc-notebook-item"}
                        onClick={() => void openNote(p)}
                      >
                        <FileText size={13} aria-hidden />
                        <span>{p.slice(dir === "(根目录)" ? 0 : dir.length + 1)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>

      <div className="oc-notebook-body">
        {!active && <p className="oc-muted">选左边一篇看原文。编辑仍在 Obsidian。</p>}
        {active && (
          <>
            <h2 className="oc-notebook-title">{active}</h2>
            {loading && <p className="oc-muted">读取中…</p>}
            {error && <p className="oc-error">{error}</p>}
            {/* ★ 刻意 <pre> 原文,不做 markdown 渲染 —— 见文件头不变量 ③。 */}
            {text !== null && <pre className="oc-notebook-text">{text}</pre>}
          </>
        )}
      </div>
    </div>
  );
}
