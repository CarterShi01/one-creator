import type { CockpitOverview } from "../../../contract/experience";
import type { MessageItem } from "../types";
import { PageScaffold } from "../ui";
import { MessageDeck } from "./MessageDeck";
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
  return (
    <PageScaffold
      eyebrow="Today"
      title="今日"
      description="先确认今天朝哪里走，再清掉只需要你本人判断的阻塞。项目执行仍回到各自工作台。"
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
