import { useEffect } from "react";
import { FileText } from "lucide-react";
import { readMemory } from "../../api";
import { useResourceBody } from "../../useResourceBody";
import { EmptyState } from "../States";
import type { Ref } from "../../types";
import { useParam } from "../../url";
import { RouteLink } from "../RouteLink";

/**
 * The project's memory — the thing that actually belongs to a project.
 *
 * The design doc for this layer names the gap exactly: memory already had an
 * index projection, ref compilation and an MCP read surface, and no human-
 * facing read surface at all. Against a mission of compiling context at two
 * resolutions, only the agent's copy had ever been built. This tab is the
 * other one.
 *
 * **A project's memory is one document, not a corpus.** The authority
 * addresses a whole project with a single `memory://project/<slug>` ref, and
 * the markdown adapter resolves it to one `memory.md`. So this renders the
 * body directly rather than making a person click through a one-item picker —
 * a list control implies a choice that does not exist.
 *
 * (The storage layout declares this store as `markdown-tree` and the design
 * chapter describes per-note addressing, which the implementation does not
 * have. That drift is pre-existing and upstream of this surface; if the tree
 * form lands, the multi-ref branch below is already the right shape for it.)
 */
export function MemoryTab({ refs, slug }: { refs?: Ref[]; slug: string }) {
  const rows = refs ?? [];
  const [doc, setDoc] = useParam("doc", { replace: false });
  const initial = rows.some((item) => item.href === doc) ? doc : undefined;
  const missingDoc = Boolean(doc && !initial);
  const { active, body, error, loading, open, reset } = useResourceBody(readMemory, initial);
  const only = rows.length === 1 ? rows[0] : undefined;
  // depend on the href rather than the ref object: a re-projected page
  // hands back a new object for the same document, and depending on identity
  // would re-fetch the body on every refresh
  const onlyHref = only?.href;

  // one document means there is nothing to choose — open it on arrival
  useEffect(() => {
    if (onlyHref) void open(onlyHref);
  }, [onlyHref, open]);
  useEffect(() => {
    if (!doc && rows.length > 1) reset();
  }, [doc, rows.length, reset]);

  if (rows.length === 0) {
    return (
      <EmptyState
        title="这个项目还没有记忆"
        hint={`${slug} 的 project.memory 下没有已索引的文档。记忆是项目长期结论的落点。`}
      />
    );
  }

  const pane = (
    <>
      {active && <div className="flex justify-end text-xs">
        <RouteLink route={{ v: "memory", knowledge: "memory", doc: active }}
          title="在跨项目知识索引中查看这份记忆">在知识索引中查看 →</RouteLink>
      </div>}
      {loading && <p style={{ color: "var(--muted)" }}>读取中…</p>}
      {missingDoc && <div className="grid gap-2">
        <p className="oc-empty">这份项目记忆不存在或当前身份不可见。</p>
        <button type="button" className="oc-btn w-fit" onClick={() => setDoc("")}>清除失效定位</button>
      </div>}
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      {body !== null && (
        body.trim()
          ? <pre className="oc-notebook-text">{body}</pre>
          : <p className="oc-empty">这份记忆还是空的。</p>
      )}
    </>
  );

  if (only) {
    return (
      <div className="grid gap-2">
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }} title={only.href}>
          {only.label}
        </span>
        {pane}
      </div>
    );
  }

  // more than one document: a picker is warranted again
  return (
    <div className="oc-notebook">
      <div className="oc-notebook-index">
        {rows.map((item) => (
          <button
            key={item.href}
            type="button"
            className={item.href === active ? "oc-notebook-item is-active" : "oc-notebook-item"}
            onClick={() => { setDoc(item.href); void open(item.href); }}
            title={item.href}
          >
            <FileText size={14} aria-hidden />
            <span className="min-w-0 flex-1 truncate">{item.label}</span>
          </button>
        ))}
      </div>
      <div className="oc-notebook-body">
        {!active && <p className="oc-empty">选择一份记忆查看原文。</p>}
        {pane}
      </div>
    </div>
  );
}
