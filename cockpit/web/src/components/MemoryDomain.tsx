import { BookOpen, FileText } from "lucide-react";
import { readMemory } from "../api";
import { useResourceBody } from "../useResourceBody";
import type { CockpitSnapshot } from "../types";

export function MemoryDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  // the open/loading/error machine is shared with the project workspace's own
  // memory and intent tabs — three copies had begun to diverge in how they
  // reported failure, which is how one surface ends up silently swallowing an
  // error the others show
  const { active, body, error, loading, open } = useResourceBody(readMemory);
  const rows = snapshot.memory
    ? [...snapshot.memory.global, ...snapshot.memory.projects]
    : [];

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
