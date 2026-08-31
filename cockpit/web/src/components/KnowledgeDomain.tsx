import type { KnowledgePage } from "../../../contract/experience";
import { PageScaffold, PageTabs } from "../ui";
import { useParam } from "../url";
import { MemoryDomain } from "./MemoryDomain";
import { NotebookDomain } from "./NotebookDomain";

export function KnowledgeDomain({ page, initial = "memory" }: {
  page: KnowledgePage;
  initial?: "memory" | "notebook";
}) {
  const [raw, setRaw] = useParam("knowledge", { defaultValue: initial });
  const view = raw === "notebook" ? "notebook" : "memory";
  return (
    <PageScaffold
      eyebrow="Cockpit / 知识"
      title="知识"
      description="系统沉淀的长期记忆与人的笔记使用同一个检索入口。"
    >
      <PageTabs
        items={[{ key: "memory", label: "记忆" }, { key: "notebook", label: "笔记" }]}
        selectedKey={view}
        onSelectionChange={setRaw}
        ariaLabel="知识来源"
      >
        {view === "memory" ? <MemoryDomain page={page} /> : <NotebookDomain page={page} />}
      </PageTabs>
    </PageScaffold>
  );
}
