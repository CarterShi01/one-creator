import { BookOpen, FileText } from "lucide-react";
import { readMemory } from "../../api";
import { useResourceBody } from "../../useResourceBody";
import { EmptyState } from "../States";
import type { Ref } from "../../types";

/**
 * A project's memory, readable in place.
 *
 * The project page has carried a "记忆目录" section for a while, but it rendered
 * `memory_refs` as a list of links and nothing else — you could see that four
 * memory documents existed and could not read a word of any of them without
 * leaving for the global Memory page and finding them again by name. The read
 * endpoint and its on-demand discipline already existed; this surface simply
 * had never been wired to it.
 */
export function MemoryTab({ refs, slug }: { refs?: Ref[]; slug: string }) {
  const { active, body, error, loading, open } = useResourceBody(readMemory);
  const rows = refs ?? [];

  if (rows.length === 0) {
    return (
      <EmptyState
        title="这个项目还没有记忆"
        hint={`${slug} 的 brain-side home 下没有已索引的记忆文档。`}
      />
    );
  }

  return (
    <div className="oc-notebook">
      <div className="oc-notebook-index">
        {rows.map((item) => (
          <button
            key={item.href}
            type="button"
            className={item.href === active ? "oc-notebook-item is-active" : "oc-notebook-item"}
            onClick={() => void open(item.href)}
            title={item.href}
          >
            <FileText size={14} aria-hidden />
            <span className="min-w-0 flex-1 truncate">{item.label}</span>
          </button>
        ))}
      </div>
      <div className="oc-notebook-body">
        {!active && (
          <p className="oc-empty">
            <BookOpen size={18} aria-hidden />
            选择一份记忆查看原文。快照只带索引，正文按需读取。
          </p>
        )}
        {loading && <p>读取中…</p>}
        {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
        {body !== null && <pre className="oc-notebook-text">{body}</pre>}
      </div>
    </div>
  );
}
