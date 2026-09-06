import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchTriageState, OFFLINE, updateTriageState, type TriageStateDto } from "./api";
import type { MessageItem } from "./types";

/**
 * Triage state, letting the message deck actually be cleared.
 *
 * Why this is needed: the deck is a pure projection, so the same blocking
 * item would reappear every ten minutes until its underlying truth
 * changes. With no notion of "I've already handled this," a founder would
 * see the same seven items the next day too — the deck degrades into a
 * monitoring wall nobody looks at within a week. Exception-first only
 * works if an exception can actually be cleared.
 *
 * Why this doesn't break the no-second-truth rule: what's stored is this
 * person's own read state, never system truth. It satisfies three
 * self-imposed limits: only a message id plus a marker is stored, never
 * any message body; online it belongs to the authenticated Account, while
 * offline development uses local storage; and once a message disappears
 * from the page its marker is pruned. So this changes whether I look at
 * something, never whether it's still blocking.
 */

const KEY = "oc-cockpit:triage:v1";

/** Snooze duration: two hours — long enough to get through a morning,
 short enough to resurface again the same day. */
export const SNOOZE_MS = 2 * 60 * 60 * 1000;

export type TriageState = "done" | "snoozed";

interface Mark {
  state: TriageState;
  /** snoozed only: the expiry timestamp. */
  until?: number;
}

type TriageMap = Record<string, Mark>;

function read(): TriageMap {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return parsed && typeof parsed === "object" ? (parsed as TriageMap) : {};
  } catch {
    // disabled storage or corrupted content should never block the deck
    // from opening — triage state is an enhancement, not a dependency
    return {};
  }
}

function write(map: TriageMap): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(map));
  } catch {
    /* private browsing and similar cases: silently degrades to
    session-only persistence */
  }
}

export interface Triage {
  /** What's left after filtering out handled items and not-yet-expired
  snoozes — what genuinely deserves the founder's attention. */
  visible: MessageItem[];
  doneCount: number;
  snoozedCount: number;
  /** The most recent marking, for undo — one step back only, no
  multi-level history. */
  lastId: string | null;
  persistence: "loading" | "synced" | "local" | "error";
  mark(id: string, state: TriageState): void;
  restore(id: string): void;
  restoreAll(): void;
}

export function useTriage(messages: MessageItem[]): Triage {
  const [map, setMap] = useState<TriageMap>(() => OFFLINE ? read() : {});
  const [lastId, setLastId] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [persistence, setPersistence] = useState<Triage["persistence"]>(OFFLINE ? "local" : "loading");
  const sequence = useRef(0);
  // Account stores the whole preference document and returns that document
  // after every mutation. Mutations must therefore arrive in issue order:
  // two quick dismissals sent concurrently can be applied by the server in
  // the opposite order, and the client-side "latest request wins" guard would
  // then accept a response that does not yet contain the earlier dismissal.
  // Keep the UI optimistic, but serialize only the tiny preference writes.
  const mutationQueue = useRef<Promise<void>>(Promise.resolve());

  const acceptRemote = useCallback((document: TriageStateDto, id: number) => {
    if (id !== sequence.current) return;
    setMap(document.marks);
    setPersistence("synced");
  }, []);

  const persist = useCallback((request: Parameters<typeof updateTriageState>[0]) => {
    const id = ++sequence.current;
    mutationQueue.current = mutationQueue.current
      .catch(() => undefined)
      .then(async () => {
        const document = await updateTriageState(request);
        acceptRemote(document, id);
      })
      .catch(() => {
        if (id === sequence.current) setPersistence("error");
      });
  }, [acceptRemote]);

  useEffect(() => {
    if (OFFLINE) return;
    const id = ++sequence.current;
    fetchTriageState()
      .then((document) => acceptRemote(document, id))
      .catch(() => {
        if (id === sequence.current) setPersistence("error");
      });
  }, [acceptRemote]);

  // a snooze expires by the clock advancing, never by the next page —
  // otherwise "snooze for two hours" would really mean "snooze until the
  // next refresh"
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(timer);
  }, []);

  // garbage collection: a marker for a message no longer in the page
  // is dropped along with it — once truth changes, read state should expire too
  useEffect(() => {
    if (!OFFLINE && persistence === "loading") return;
    setMap((prev) => {
      const live = new Set(messages.map((m) => m.id));
      const next: TriageMap = {};
      for (const [id, mark] of Object.entries(prev)) if (live.has(id)) next[id] = mark;
      if (Object.keys(next).length === Object.keys(prev).length) return prev;
      if (OFFLINE) write(next);
      return next;
    });
    if (!OFFLINE && persistence !== "loading") {
      persist({ operation: "prune", message_ids: messages.map((message) => message.id) });
    }
  }, [messages, persistence, persist]);

  const update = useCallback((fn: (prev: TriageMap) => TriageMap,
    request: Parameters<typeof updateTriageState>[0]) => {
    setMap((prev) => {
      const next = fn(prev);
      if (OFFLINE) write(next);
      return next;
    });
    if (!OFFLINE) {
      persist(request);
    }
  }, [persist]);

  const mark = useCallback(
    (id: string, state: TriageState) => {
      update((prev) => ({
        ...prev,
        [id]: state === "snoozed" ? { state, until: Date.now() + SNOOZE_MS } : { state },
      }), { operation: "mark", message_id: id, state });
      setLastId(id);
    },
    [update],
  );

  const restore = useCallback(
    (id: string) => {
      update((prev) => {
        const { [id]: _dropped, ...rest } = prev;
        return rest;
      }, { operation: "restore", message_id: id });
      setLastId((cur) => (cur === id ? null : cur));
    },
    [update],
  );

  const restoreAll = useCallback(() => {
    update(() => ({}), { operation: "restore_all" });
    setLastId(null);
  }, [update]);

  const { visible, doneCount, snoozedCount } = useMemo(() => {
    const shown: MessageItem[] = [];
    let done = 0;
    let snoozed = 0;
    for (const m of messages) {
      const mark = map[m.id];
      if (mark?.state === "done") {
        if (m.resolution === "source") {
          shown.push(m);
          continue;
        }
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

  return { visible, doneCount, snoozedCount, lastId, persistence, mark, restore, restoreAll };
}
