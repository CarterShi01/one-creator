import { useEffect } from "react";
import { BookOpen, FileText } from "lucide-react";
import { readMemory } from "../api";
import { useResourceBody } from "../useResourceBody";
import type { KnowledgePage } from "../../../contract/experience";
import { useParam } from "../url";
import { cockpitRouteForRef } from "../refs";
import { RouteLink } from "./RouteLink";

export function MemoryDomain({ page }: { page: KnowledgePage }) {
  // the open/loading/error machine is shared with the project workspace's own
  // memory and intent tabs — three copies had begun to diverge in how they
  // reported failure, which is how one surface ends up silently swallowing an
  // error the others show
  const rows = page.memory
    ? [...page.memory.global, ...page.memory.projects]
    : [];
  const [doc, setDoc] = useParam("doc", { replace: false });
  const initial = rows.some((entry) => String(entry.ref ?? "") === doc) ? doc : undefined;
  const missingDoc = Boolean(doc && !initial);
  const { active, body, error, loading, open, reset } = useResourceBody(readMemory, initial);
  const activeRoute = active ? cockpitRouteForRef(active) : null;
  const projectRoute = activeRoute?.kind === "projects" ? activeRoute : null;

  // Back from an opened document removes `doc`; the reading pane must follow
  // the URL instead of retaining a stale body in component state.
  useEffect(() => { if (!doc) reset(); }, [doc, reset]);

  if (page.memory === null) {
    return <section className="oc-page"><h2>记忆</h2><p className="oc-empty">记忆源暂不可达，不代表没有已沉淀的知识。</p></section>;
  }
  return (
    <section className="oc-page">
      <header className="oc-page-head"><div><span className="oc-eyebrow">知识与系统沉淀</span><h2>记忆</h2></div></header>
      <p className="oc-muted">页面只带授权索引；正文仅在你点开后按需读取。</p>
      <div className="oc-notebook">
        <div className="oc-notebook-index">
          {rows.length === 0 && <p className="oc-empty">记忆源已确认当前范围还没有文档。</p>}
          {rows.map((entry) => {
            const ref = String(entry.ref ?? "");
            const label = String(entry.name ?? entry.slug ?? ref);
            return <button key={ref} type="button" className={ref === active ? "oc-notebook-item is-active" : "oc-notebook-item"}
              onClick={() => { setDoc(ref); void open(ref); }}><FileText size={14} aria-hidden />{label}<small>{Number(entry.bytes ?? 0)} B</small></button>;
          })}
        </div>
        <div className="oc-notebook-body">
          {projectRoute && <div className="mb-2 flex justify-end text-xs">
            <RouteLink route={projectRoute} title="回到这份记忆所属的项目">在项目中查看 →</RouteLink>
          </div>}
          {!active && !missingDoc && <p className="oc-empty"><BookOpen size={18} aria-hidden />选择一份记忆查看原文。</p>}
          {missingDoc && <div className="grid gap-2">
            <p className="oc-empty">这份记忆不存在或当前身份不可见。</p>
            <button type="button" className="oc-btn w-fit" onClick={() => setDoc("")}>清除失效定位</button>
          </div>}
          {loading && <p>读取中…</p>}
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
          {body !== null && <pre className="oc-notebook-text">{body}</pre>}
        </div>
      </div>
    </section>
  );
}
