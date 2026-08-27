import type { WorkItemProjection } from "../../contract/work-item";
import type { CardGraph } from "../../contract/board";
import type { MessageItem } from "./types";
import { graphFor } from "./board-scope";

export interface MessageWorkItemLinks {
  byMessage: Map<string, { id: string; title: string }>;
  countByWorkItem: Map<string, number>;
}

const EMPTY: MessageWorkItemLinks = { byMessage: new Map(), countByWorkItem: new Map() };

function workItemRefs(item: WorkItemProjection, graphs: CardGraph[] | null): string[] {
  const refs = [item.work_unit, item.artifact_index, item.root_card]
    .filter((ref): ref is NonNullable<typeof ref> => ref != null)
    .map((ref) => ref.href);
  // reference parsing and matching lives in exactly one place — this used
  // to be copied verbatim into another component too, so changing the
  // scheme meant remembering to update both, and a missed spot would
  // silently stop linking messages rather than error
  const graph = graphFor(item, graphs);
  if (graph) refs.push(...graph.cards.map((card) => `kanban://${graph.board}/${card.id}`));
  return [...new Set(refs)];
}

export function linkMessagesToWorkItems(
  messages: MessageItem[],
  workitems: WorkItemProjection[] | null,
  graphs: CardGraph[] | null,
): MessageWorkItemLinks {
  if (workitems == null || workitems.length === 0) return EMPTY;

  const owner = new Map<string, WorkItemProjection | null>();
  const boardOwner = new Map<string, WorkItemProjection | null>();
  for (const item of workitems) {
    for (const href of workItemRefs(item, graphs)) {
      if (!owner.has(href)) owner.set(href, item);
      else if (owner.get(href) !== item) owner.set(href, null);
    }
    // A WorkItem owns its dedicated Work Unit board. This bounded identity is
    // enough to link an attention row without loading the board's full graph.
    if (item.board) {
      const prefix = `kanban://${item.board}/`;
      if (!boardOwner.has(prefix)) boardOwner.set(prefix, item);
      else if (boardOwner.get(prefix) !== item) boardOwner.set(prefix, null);
    }
  }

  const byMessage = new Map<string, { id: string; title: string }>();
  const countByWorkItem = new Map<string, number>();
  for (const message of messages) {
    const hrefs = [message.evidence_ref.href, message.action_ref?.href]
      .filter((href): href is string => typeof href === "string" && href.length > 0);
    const hits = new Set<WorkItemProjection>();
    let ambiguous = false;
    for (const href of hrefs) {
      const prefix = [...boardOwner.keys()].find((candidate) => href.startsWith(candidate));
      if (!owner.has(href) && !prefix) continue;
      const item = owner.has(href) ? owner.get(href) : boardOwner.get(prefix!);
      if (item == null) {
        ambiguous = true;
        break;
      }
      hits.add(item);
    }
    if (ambiguous || hits.size !== 1) continue;
    const [item] = hits;
    byMessage.set(message.id, { id: item.id, title: item.title });
    countByWorkItem.set(item.id, (countByWorkItem.get(item.id) ?? 0) + 1);
  }
  return { byMessage, countByWorkItem };
}
