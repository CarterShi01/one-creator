import type { TaskProjection } from "../../contract/task";
import type { MessageItem } from "./types";

/**
 * 消息 ↔ 工作项的双向指针。
 *
 * ## 为什么是指针,不是合并
 * 两者本体不同,且**正交**:
 *
 * | | 工作项状态 | 消息 |
 * |---|---|---|
 * | 本体 | 属性 —— 对象自己就有 | 事件 —— 发生了一件事 |
 * | 时间 | 持续、幂等 | 一次性、有到达时刻 |
 * | 消费 | 看一眼就知道 | triage 掉就不再占带宽 |
 *
 * 推论(最容易做错的一条):**triage 一条消息不改变工作项状态**,
 * 反过来状态变了也不会自动清消息。一个工作项停在「阻塞 × 等我」,
 * 不管有没有消息在催,它都在那儿等着。消息只是**送达机制**。
 *
 * 所以这里只连指针:收件箱是"推"(今天有什么新变成需要我的,会清空),
 * 运行页是"拉"(所有还没了结的,按状态摆开,不会清空)。
 *
 * ## 为什么在前端派生,而不是让后端多发一个字段
 * 两条清单都已经在同一份快照里,链接是它们的纯函数。后端多发一个 `work_item`
 * 字段等于把同一件事写两遍,还得在 partner 裁剪里再维护一次可见性。
 * 在前端派生则天然正确:web 只看得到**已被裁剪过**的 messages 与 tasks,
 * partner 因此只可能连到自己看得见的工作项。
 *
 * ## 判据:ref 精确相等,歧义留空
 * 消息的 evidence/action ref 与工作项自己声明的 evidence/artifact/backend 原生证据
 * **撞上同一个 href** 才算命中。不做 substring 猜测(`kanban://a/3` 会命中 `kanban://a/31`),
 * 命中多个工作项就**不连** —— 歧义就是未知,不挑一个充数。
 */
export interface MessageWorkItemLinks {
  /** message.id → 它落在哪个工作项上 */
  byMessage: Map<string, { id: string; title: string }>;
  /** 工作项 id → 指向它的消息条数 */
  countByTask: Map<string, number>;
}

const EMPTY: MessageWorkItemLinks = { byMessage: new Map(), countByTask: new Map() };

/** 工作项自己声明的可寻址证据。刻意不含 `next_action.surface` —— 那是"去哪儿干活",不是证据。 */
function taskRefs(task: TaskProjection): string[] {
  const refs = [...task.evidence, ...(task.artifacts ?? [])];
  if (task.execution.kind === "backend") refs.push(...task.execution.nativeEvidence);
  return refs.map((ref) => ref.href).filter(Boolean);
}

export function linkMessagesToWorkItems(
  messages: MessageItem[],
  tasks: TaskProjection[] | null,
): MessageWorkItemLinks {
  if (tasks == null || tasks.length === 0) return EMPTY;

  // href → 认领它的工作项;`null` = 被多个工作项认领,该 href 不可用于定位
  const owner = new Map<string, TaskProjection | null>();
  for (const task of tasks) {
    for (const href of taskRefs(task)) {
      if (!owner.has(href)) owner.set(href, task);
      else if (owner.get(href) !== task) owner.set(href, null);
    }
  }

  const byMessage = new Map<string, { id: string; title: string }>();
  const countByTask = new Map<string, number>();
  for (const message of messages) {
    const hrefs = [message.evidence_ref.href, message.action_ref?.href]
      .filter((href): href is string => typeof href === "string" && href.length > 0);
    const hits = new Set<TaskProjection>();
    let ambiguous = false;
    for (const href of hrefs) {
      if (!owner.has(href)) continue;
      const task = owner.get(href);
      if (task == null) { ambiguous = true; break; }
      hits.add(task);
    }
    if (ambiguous || hits.size !== 1) continue;
    const [task] = hits;
    byMessage.set(message.id, { id: task.id, title: task.title });
    countByTask.set(task.id, (countByTask.get(task.id) ?? 0) + 1);
  }
  return { byMessage, countByTask };
}
