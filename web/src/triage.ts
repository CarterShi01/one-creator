import { useCallback, useEffect, useMemo, useState } from "react";
import type { MessageItem } from "./types";

/**
 * 分诊状态 —— 让消息甲板**能被清空**。
 *
 * 为什么需要它:甲板是纯投影,同一条阻塞在真相源变化前会每 10 分钟重新出现一次。
 * 没有"我已经处理过了"的概念,创始人第二天看到的还是昨天那七条 —— 甲板于是退化成监控墙,
 * 一周后没人再看。**exception-first 的前提是异常能被消掉。**
 *
 * 为什么不破"无第二真相源"(ADR-0062 裁决 A):这里存的是**这个人的阅读状态**,
 * 不是系统的真相。它满足三条自限:
 *   1. 只存 message id + 标记,不存任何消息正文;
 *   2. 只落 localStorage,**不写 bus、不回私域**;
 *   3. 消息一旦从快照里消失(= 真相已变),它的标记立即被 GC —— 状态永远不比真相长寿。
 * 所以它改变的是"我看不看",不是"是不是还阻塞着"。
 */

const KEY = "oc-cockpit:triage:v1";

/** 稍后 = 2 小时。够跨过一个上午,又短到当天一定会再问一次。 */
export const SNOOZE_MS = 2 * 60 * 60 * 1000;

export type TriageState = "done" | "snoozed";

interface Mark {
  state: TriageState;
  /** 仅 snoozed:到期时间戳。 */
  until?: number;
}

type TriageMap = Record<string, Mark>;

function read(): TriageMap {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return parsed && typeof parsed === "object" ? (parsed as TriageMap) : {};
  } catch {
    // 存储被禁用/内容损坏都不该让甲板打不开 —— 分诊状态是增益,不是依赖
    return {};
  }
}

function write(map: TriageMap): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(map));
  } catch {
    /* 无痕模式等场景:静默降级为"本次会话有效" */
  }
}

export interface Triage {
  /** 过滤掉已处理 / 未到期的稍后之后,真正该占创始人带宽的那些。 */
  visible: MessageItem[];
  doneCount: number;
  snoozedCount: number;
  /** 最近一次标记,给"撤销"用;撤销一次只回退一步,不做多级历史。 */
  lastId: string | null;
  mark(id: string, state: TriageState): void;
  restore(id: string): void;
  restoreAll(): void;
}

export function useTriage(messages: MessageItem[]): Triage {
  const [map, setMap] = useState<TriageMap>(read);
  const [lastId, setLastId] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  // snooze 到期靠时钟推进,不靠下一次快照 —— 否则"稍后 2 小时"会变成"稍后到下次刷新"
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(timer);
  }, []);

  // GC:快照里已不存在的消息,其标记一并丢弃(真相变了,阅读状态就该失效)
  useEffect(() => {
    setMap((prev) => {
      const live = new Set(messages.map((m) => m.id));
      const next: TriageMap = {};
      for (const [id, mark] of Object.entries(prev)) if (live.has(id)) next[id] = mark;
      if (Object.keys(next).length === Object.keys(prev).length) return prev;
      write(next);
      return next;
    });
  }, [messages]);

  const update = useCallback((fn: (prev: TriageMap) => TriageMap) => {
    setMap((prev) => {
      const next = fn(prev);
      write(next);
      return next;
    });
  }, []);

  const mark = useCallback(
    (id: string, state: TriageState) => {
      update((prev) => ({
        ...prev,
        [id]: state === "snoozed" ? { state, until: Date.now() + SNOOZE_MS } : { state },
      }));
      setLastId(id);
    },
    [update],
  );

  const restore = useCallback(
    (id: string) => {
      update((prev) => {
        const { [id]: _dropped, ...rest } = prev;
        return rest;
      });
      setLastId((cur) => (cur === id ? null : cur));
    },
    [update],
  );

  const restoreAll = useCallback(() => {
    update(() => ({}));
    setLastId(null);
  }, [update]);

  const { visible, doneCount, snoozedCount } = useMemo(() => {
    const shown: MessageItem[] = [];
    let done = 0;
    let snoozed = 0;
    for (const m of messages) {
      const mark = map[m.id];
      if (mark?.state === "done") {
        done += 1;
        continue;
      }
      if (mark?.state === "snoozed" && (mark.until ?? 0) > now) {
        snoozed += 1;
        continue;
      }
      shown.push(m);
    }
    return { visible: shown, doneCount: done, snoozedCount: snoozed };
  }, [messages, map, now]);

  return { visible, doneCount, snoozedCount, lastId, mark, restore, restoreAll };
}
