import { BookOpen, Brain } from "lucide-react";
import type { KnowledgePage } from "../../../contract/experience";
import { useParam } from "../url";
import { MemoryDomain } from "./MemoryDomain";
import { NotebookDomain } from "./NotebookDomain";

export function KnowledgeDomain({ snapshot, initial = "memory" }: {
  snapshot: KnowledgePage;
  initial?: "memory" | "notebook";
}) {
  const [raw, setRaw] = useParam("knowledge", { defaultValue: initial });
  const view = raw === "notebook" ? "notebook" : "memory";
  return (
    <section className="grid gap-3">
      <div className="oc-page-head">
        <div>
          <h1 className="oc-page-title">知识</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>系统沉淀的长期记忆与人的笔记使用同一个检索入口。</p>
        </div>
        <div className="oc-segment" role="tablist" aria-label="知识来源">
          <button type="button" role="tab" aria-selected={view === "memory"} aria-pressed={view === "memory"} onClick={() => setRaw("memory")}>
            <Brain size={13} aria-hidden />记忆
          </button>
          <button type="button" role="tab" aria-selected={view === "notebook"} aria-pressed={view === "notebook"} onClick={() => setRaw("notebook")}>
            <BookOpen size={13} aria-hidden />笔记
          </button>
        </div>
      </div>
      {view === "memory" ? <MemoryDomain snapshot={snapshot} /> : <NotebookDomain snapshot={snapshot} />}
    </section>
  );
}
