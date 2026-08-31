import type { AutomationPage } from "../../../contract/experience";
import { Button, ErrorState, LoadingState, PageScaffold, PageTabs } from "../ui";
import { useParam, useSearchParams } from "../url";
import { AssistantCapabilities } from "./AssistantCapabilities";
import { AssistantChat } from "./AssistantChat";
import { CronDomain } from "./CronDomain";

type AssistantTab = "chat" | "automation" | "capabilities";

const ASSISTANT_TABS = [
  { key: "chat", label: "对话" },
  { key: "automation", label: "自动化" },
  { key: "capabilities", label: "能力与连接" },
];

export function AssistantDomain({
  automationQuery,
  onAutomationChanged,
  actionTargetRef,
  onLaunchProject,
}: {
  automationQuery: {
    data?: AutomationPage;
    isPending: boolean;
    isError: boolean;
    error: Error | null;
    refetch: () => unknown;
  };
  onAutomationChanged: () => void;
  actionTargetRef?: string;
  onLaunchProject?: () => void;
}) {
  const search = useSearchParams();
  const [raw, setRaw] = useParam("assistant", { defaultValue: "chat" });
  const legacy = search.get("v");
  const tab: AssistantTab = legacy === "cron" ? "automation"
    : raw === "automation" || raw === "capabilities" ? raw : "chat";
  return (
    <PageScaffold
      eyebrow="Cockpit / 助理"
      title="助理"
      description="常驻 Hermes 替你回答、记住定期事项，并管理自己依赖的能力。"
    >
      <PageTabs items={ASSISTANT_TABS} selectedKey={tab} onSelectionChange={(key) => setRaw(key)} ariaLabel="助理视图">
        {tab === "chat" && <AssistantChat actionTargetRef={actionTargetRef} onLaunchProject={onLaunchProject} />}
        {tab === "automation" && (
          automationQuery.isPending ? <LoadingState label="正在读取自动化事项…" />
            : automationQuery.isError ? <ErrorState title="自动化暂不可用" description={automationQuery.error?.message ?? "请检查数据源后重试。"} action={<Button onPress={() => void automationQuery.refetch()}>重试</Button>} />
              : automationQuery.data && <CronDomain jobs={automationQuery.data.jobs} canWrite onChanged={onAutomationChanged} />
        )}
        {tab === "capabilities" && <AssistantCapabilities />}
      </PageTabs>
    </PageScaffold>
  );
}
