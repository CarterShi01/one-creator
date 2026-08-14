import { useState } from "react";
import { BookOpen, FileText } from "lucide-react";
import { ApiError, readMemory } from "../api";
import type { CockpitSnapshot } from "../types";

export function MemoryDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  const [active, setActive] = useState<string | null>(null);
  const [body, setBody] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const rows = snapshot.memory
    ? [...snapshot.memory.global, ...snapshot.memory.projects]
    : [];

  async function open(ref: string) {
    setActive(ref); setBody(null); setError(null); setLoading(true);
    try {
      const result = await readMemory(ref);
      setBody(result.content + (result.truncated ? "\n…(truncated)" : ""));
    } catch (reason) {
      setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason));
    } finally { setLoading(false); }
  }

  if (snapshot.memory === null) {
    return <section className="oc-page"><h1>Memory</h1><p className="oc-empty">Memory Authority 不可达，不等于没有记忆。</p></section>;
  }
  return (
    <section className="oc-page">
      <header className="oc-page-head"><div><span className="oc-eyebrow">知识与系统沉淀</span><h1>Memory</h1></div></header>
      <p className="oc-muted">快照只带授权索引；正文仅在你点开后按需读取。</p>
      <div className="oc-notebook">
        <div className="oc-notebook-index">
          {rows.length === 0 && <p className="oc-empty">Authority 已确认当前范围没有 Memory 文档。</p>}
          {rows.map((entry) => {
            const ref = String(entry.ref ?? "");
            const label = String(entry.name ?? entry.slug ?? ref);
            return <button key={ref} type="button" className={ref === active ? "oc-notebook-item is-active" : "oc-notebook-item"}
              onClick={() => void open(ref)}><FileText size={14} aria-hidden />{label}<small>{Number(entry.bytes ?? 0)} B</small></button>;
          })}
        </div>
        <div className="oc-notebook-body">
          {!active && <p className="oc-empty"><BookOpen size={18} aria-hidden />选择一份 Memory 查看原文。</p>}
          {loading && <p>读取中…</p>}
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
          {body !== null && <pre className="oc-notebook-text">{body}</pre>}
        </div>
      </div>
    </section>
  );
}
