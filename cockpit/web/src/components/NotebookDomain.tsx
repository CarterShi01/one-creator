import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronRight, FileText, Search } from "lucide-react";
import { ApiError, readNote } from "../api";
import type { KnowledgePage } from "../../../contract/experience";
import { useParam } from "../url";

/**
 * The notebook page: notebook's read-only browsing surface.
 *
 * Why it exists: the cockpit's other domains are all about now and
 * should-be — what's running, what should matter, what just happened —
 * with nothing answering "what did I already figure out." The moment a
 * person needs to look back is exactly while already working in the
 * cockpit, and switching to the external editor is a context switch.
 *
 * An earlier decision said notebook needs no page of its own, arguing that
 * an external editor is already the best tool for it. This reverses only
 * the first half of that reasoning: that argument was about editing, not
 * browsing — the existing agent-facing interfaces for reading and writing
 * notes cover neither one, since none of them let a person simply open and
 * read the raw text.
 *
 * Three invariants, read before touching this file: read-only — there is
 * no editor here and there should never be one, writes go through the
 * existing capture path (bot and the action plane), and the external
 * editor remains the sole editor; bodies never enter the page — the
 * index comes from the page's own metadata-only notebook field, and a
 * body is fetched on demand only when an entry is opened, never stuffed
 * into the page for the sake of speed; and raw text is the product —
 * markdown source is deliberately rendered as preformatted text, not rich
 * text, since the need itself is to see the original, and a rich-text
 * renderer is exactly the kind of thing that hides it.
 *
 * The other half of the earlier decision still holds: flattening the full
 * index into one list page pours unbounded content into bounded bandwidth,
 * so this page handles it with search plus directory grouping plus
 * collapsed-by-default, rather than laying everything flat at once.
 */
export function NotebookDomain({ page }: { page: KnowledgePage }) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [active, setActive] = useParam("note", { replace: false });
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const requestSequence = useRef(0);

  // null means the source is unreachable, [] means confirmed empty. Both
  // render an empty state, but with different copy — see the unreachable
  // handling below
  const unreachable = page.notebook === null;
  const paths = useMemo(
    () => (page.notebook ?? []).map((e) => String(e.name ?? "")).filter(Boolean),
    [page.notebook],
  );

  // grouped by directory — the top-level directories are notebook's own
  // existing structure, no separate classification invented here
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

  // a matched group auto-expands during search — otherwise finding a
  // result would still need another click, defeating the search
  const expanded = query.trim() ? new Set(groups.map(([dir]) => dir)) : open;
  const activeDirectory = active && groups.some(([directory]) => directory === active);
  const missingTarget = Boolean(active && !paths.includes(active) && !activeDirectory);

  const openNote = useCallback(async (path: string) => {
    const request = ++requestSequence.current;
    setActive(path);
    setLoading(true);
    setError(null);
    setText(null);
    try {
      const res = await readNote(path);
      // the authoritative response shape is {file, content}, never {text} —
      // do not revert this
      if (request === requestSequence.current) {
        setText(typeof res.content === "string" ? res.content : "(这一篇是空的)");
      }
    } catch (e) {
      // a 403 is the server's own authorization boundary, not a bug — a
      // boundary, stated honestly rather than disguised as a load failure
      if (request === requestSequence.current) {
        setError(
          e instanceof ApiError
            ? e.status === 403
              ? "笔记正文只对创始人开放。"
              : `${e.status}:${e.detail || e.message}`
            : String(e),
        );
      }
    } finally {
      if (request === requestSequence.current) setLoading(false);
    }
  }, [setActive]);

  useEffect(() => {
    if (!active) {
      requestSequence.current += 1;
      setText(null); setError(null); setLoading(false);
      return;
    }
    if (paths.includes(active)) {
      void openNote(active);
      return;
    }
    // A directory ref such as notebook://inbox is still a useful landing
    // position: expand the matching group without pretending it is a file.
    if (groups.some(([directory]) => directory === active)) {
      requestSequence.current += 1;
      setText(null); setError(null); setLoading(false);
      setOpen((current) => new Set(current).add(active));
      return;
    }
    requestSequence.current += 1;
    setText(null); setError(null); setLoading(false);
  }, [active, paths, groups, openNote]);

  if (paths.length === 0) {
    return (
      <div className="oc-empty">
        <p>{unreachable ? "读不到笔记索引。" : "还没有笔记。"}</p>
        <p className="oc-muted">
          {unreachable
            ? "笔记源暂不可达（不代表没有笔记）—— 请检查 Vault 配置和笔记源连接状态。"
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
                        onClick={() => setActive(p)}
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
            {activeDirectory && <p className="oc-muted">已展开这个目录；请从左侧选择其中一篇笔记。</p>}
            {missingTarget && <div className="grid gap-2">
              <p className="oc-error">这篇笔记不存在或当前身份不可见。</p>
              <button type="button" className="oc-btn w-fit" onClick={() => setActive("")}>清除失效定位</button>
            </div>}
            {loading && <p className="oc-muted">读取中…</p>}
            {error && <p className="oc-error">{error}</p>}
            {/* deliberately raw preformatted text, never markdown-rendered —
                see invariant three in the module docstring. */}
            {text !== null && <pre className="oc-notebook-text">{text}</pre>}
          </>
        )}
      </div>
    </div>
  );
}
