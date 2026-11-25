import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import type { AttentionModule } from "@oc/contract/automation";
import { queryClient } from "./client";
import { hubApi } from "./hub.api";
import { hubQueries } from "./hub.queries";
import { queryKeys } from "./keys";
import { useAfterFirstPaint } from "./staging";

const pending = new Set<string>();

/**
 * The person is looking at this project, task or area: clear its "an Agent
 * changed something here" dot. Nothing is sent unless that module has an
 * unseen change, so opening a page costs no request in the common case.
 */
export function useSeen(module: AttentionModule, subjectRef: string | null | undefined): void {
  // Read once the page itself has painted: the dot is not what a first open waits for.
  const attention = useQuery({ ...hubQueries.attention(), refetchInterval: false, enabled: useAfterFirstPaint() });
  const unseen = attention.data?.modules[module]?.unseen ?? 0;
  useEffect(() => {
    if (!subjectRef || !unseen || pending.has(subjectRef)) return;
    pending.add(subjectRef);
    void hubApi.markSeen(subjectRef)
      .then((result) => result.changed ? queryClient.invalidateQueries({ queryKey: queryKeys.hub.all }) : undefined)
      .catch(() => undefined)
      .finally(() => { pending.delete(subjectRef); });
  }, [subjectRef, unseen]);
}
