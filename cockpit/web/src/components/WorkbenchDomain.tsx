import { useParam } from "../url";
import { PageScaffold, PageTabs } from "../ui";
import { RuntimeWorkbench } from "./RuntimeWorkbench";
import { RuntimeCenter } from "./runtime/RuntimeCenter";

type WorkbenchTab = "center" | "execution";
const WORKBENCH_TABS = [
  { key: "center", label: "运行中心" },
  { key: "execution", label: "执行台" },
];

/** One work domain with two faces: control/observation and live execution. */
export function WorkbenchDomain() {
  const [raw, setRaw] = useParam("workbench", { defaultValue: "center" });
  const tab: WorkbenchTab = raw === "execution" ? "execution" : "center";

  return (
    <PageScaffold
      eyebrow="Cockpit / 工作台"
      title="工作台"
      description="在运行中心管理执行资源，在执行台进入具体 Session、终端与文件现场。"
      className={tab === "execution" ? "ui-page-scaffold--workbench" : undefined}
    >
      <PageTabs items={WORKBENCH_TABS} selectedKey={tab} onSelectionChange={(key) => setRaw(key)} ariaLabel="工作台视图">
        {tab === "center" ? <RuntimeCenter /> : <RuntimeWorkbench />}
      </PageTabs>
    </PageScaffold>
  );
}
