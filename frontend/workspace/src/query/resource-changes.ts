import type { QueryClient, QueryKey } from "@tanstack/react-query";
import type { ResourceChangeBridge, ResourceKind, ResourceNotice, ResourceStreamState } from "../platform/resource-changes";
import { requestConnectionEpoch, requestEpoch } from "../platform/request-context";
import { connectionState, observeConnectionState, updateConnectionState } from "./connection-state";
import { invalidateClientIdentity } from "./persistence";

const affected: Readonly<Record<ResourceKind, readonly string[]>> = {
  message: ["message", "hub", "mobile-next"],
  // An Agent archived a session or rewrote its self-description; an Agent or
  // hosting computer came online, went offline or changed (the dispatch roster).
  agent: ["agent", "hub", "work"],
  work: ["work", "agent", "space", "space-files", "hub", "mobile-next", "command-search"],
  project: ["space", "space-files", "work", "agent", "mobile-next", "command-search"],
  space: ["space", "space-files", "work", "operations", "command-search"],
  team: ["operations", "space", "space-files", "agent", "work"],
  account: [],
  information: ["information"],
  resident: ["resident", "automation", "agent", "space"],
  automation: ["hub"],
  system: ["system", "deployment-probe", "operations", "server-info", "actions"],
};

export function resourceAffectsQuery(resource: ResourceKind, key: QueryKey): boolean {
  return affected[resource].includes(String(key[0]));
}

export function fallbackPoll(milliseconds: number | false): number | false {
  return connectionState().live === "live" ? false : milliseconds;
}

export function initializeResourceChanges(client: QueryClient, port: ResourceChangeBridge | null): () => void {
  let stopFeed: (() => void) | null = null;
  let attachedEpoch: number | null = null;
  let generation = 0;
  let syncing = false;
  let stopped = false;

  const setState = (live: ResourceStreamState) => {
    if (connectionState().live === live) return;
    updateConnectionState({ live });
    // QueryObserver recomputes polling timers even when retained data is unchanged.
    for (const query of client.getQueryCache().getAll()) query.setState({});
  };
  const epoch = () => port?.owner === "main" ? requestConnectionEpoch() : requestEpoch();
  const enabled = () => {
    const principal = client.getQueryData<{ authed?: boolean; principal?: { id?: string } }>(["deployment-probe", "principal"]);
    const connection = connectionState();
    return connection.identityVerified && !connection.transitioning && connection.compatible
      && principal?.authed === true && typeof principal.principal?.id === "string";
  };
  const disconnect = () => {
    generation++;
    stopFeed?.();
    stopFeed = null;
    attachedEpoch = null;
    setState("idle");
  };
  const receive = (notice: ResourceNotice) => {
    if (stopped || !enabled() || notice.epoch !== epoch()) return;
    if (notice.type === "state") setState(notice.state);
    else if (notice.type === "reset") {
      void client.invalidateQueries();
    } else if (notice.type === "identity" || notice.change.resource === "account") {
      disconnect();
      void invalidateClientIdentity(client);
    } else {
      void client.invalidateQueries({ predicate: (query) => resourceAffectsQuery(notice.change.resource, query.queryKey) });
    }
  };
  const sync = () => {
    if (stopped || syncing) return;
    syncing = true;
    try {
      if (!port || !enabled()) { if (stopFeed) disconnect(); return; }
      const currentEpoch = epoch();
      if (stopFeed && attachedEpoch === currentEpoch) return;
      if (stopFeed) disconnect();
      attachedEpoch = currentEpoch;
      const current = ++generation;
      stopFeed = port.observe(receive);
      void port.state().then((notice) => {
        if (current !== generation) return;
        receive(notice);
        if (port.owner === "main" && notice.type === "state" && notice.state === "live") {
          receive({ type: "reset", epoch: notice.epoch });
        }
      }, () => { if (current === generation) setState("degraded"); });
    } finally { syncing = false; }
  };
  const stopCache = client.getQueryCache().subscribe(sync);
  const stopConnection = observeConnectionState(sync);
  sync();
  return () => { stopped = true; stopCache(); stopConnection(); disconnect(); };
}
