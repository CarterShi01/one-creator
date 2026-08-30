import { AlarmClock, Bot, PlugZap } from "lucide-react";
import type { AutomationPage } from "../../../contract/experience";
import { useParam, useSearchParams } from "../url";
import { AssistantCapabilities } from "./AssistantCapabilities";
import { AssistantChat } from "./AssistantChat";
import { CronDomain } from "./CronDomain";

type AssistantTab = "chat" | "automation" | "capabilities";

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
    <section className="grid gap-3">
      <div className="oc-page-head">
        <div><h1 className="oc-page-title">助理</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>常驻 Hermes 替你回答、记住定期事项，并管理自己依赖的能力。</p></div>
        <div className="oc-segment" role="tablist" aria-label="助理视图">
          <button type="button" role="tab" aria-selected={tab === "chat"} onClick={() => setRaw("chat")}><Bot size={13} />对话</button>
          <button type="button" role="tab" aria-selected={tab === "automation"} onClick={() => setRaw("automation")}><AlarmClock size={13} />自动化</button>
          <button type="button" role="tab" aria-selected={tab === "capabilities"} onClick={() => setRaw("capabilities")}><PlugZap size={13} />能力与连接</button>
        </div>
      </div>
      {tab === "chat" && <AssistantChat actionTargetRef={actionTargetRef} onLaunchProject={onLaunchProject} />}
      {tab === "automation" && (
        automationQuery.isPending ? <p role="status" className="oc-muted">正在读取自动化事项…</p>
          : automationQuery.isError ? <div role="alert" className="oc-state"><span>{automationQuery.error?.message ?? "自动化暂不可用"}</span><button className="oc-btn" onClick={() => void automationQuery.refetch()}>重试</button></div>
            : automationQuery.data && <CronDomain jobs={automationQuery.data.jobs} canWrite onChanged={onAutomationChanged} />
      )}
      {tab === "capabilities" && <AssistantCapabilities />}
    </section>
  );
}
