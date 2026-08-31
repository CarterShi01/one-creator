import type { CockpitOverview } from "../../../contract/experience";
import { cockpitRouteForRef } from "../refs";
import type { MessageItem } from "../types";
import { PageScaffold } from "../ui";
import { MessageDeck } from "./MessageDeck";
import { RouteLink } from "./RouteLink";
import { TodayOverview } from "./TodayOverview";

export function TodayDomain({
  page,
  keyboard,
  onOpenMessages,
  onNote,
}: {
  page: CockpitOverview;
  keyboard: boolean;
  onOpenMessages: (lens: "decide" | "know") => void;
  onNote: (message: MessageItem) => void;
}) {
  const mainlineRoute = page.focus.mainline_ref ? cockpitRouteForRef(page.focus.mainline_ref) : null;
  const mainline = page.focus.mainline || "尚未设置主线";

  const action = !page.sources.focus?.ok
    ? <span className="oc-tag" title="当前主线">主线源不可用</span>
    : mainlineRoute
      ? <RouteLink className="oc-tag" route={mainlineRoute} title="打开当前主线对象">{mainline} →</RouteLink>
      : <span className="oc-tag" title="当前主线">{mainline}</span>;

  return (
    <PageScaffold
      eyebrow="Today"
      title="今日"
      description="集中处理需要你判断的消息，并掌握主线与系统状态。项目任务仍在项目工作台管理。"
      actions={action}
    >
      <TodayOverview page={page} onOpenMessages={onOpenMessages} />
      <MessageDeck
        messages={page.messages}
        generatedAt={page.assembled_at}
        keyboard={keyboard}
        onNote={onNote}
      />
    </PageScaffold>
  );
}
