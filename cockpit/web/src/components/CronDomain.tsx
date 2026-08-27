import { useState } from "react";
import { Plus } from "lucide-react";
import type { CronJobProjection } from "../types";
import type { CronJobDetail } from "../../../contract/cron";
import { DomainHeading } from "./DomainBits";
import { CronPanel } from "./CronPanel";
import { CronJobDrawer } from "./CronJobDrawer";
import { CronFormDrawer } from "./CronFormDrawer";
import { useParam } from "../url";

/**
 * The scheduled channel, answering "what is the system doing on its own
 * while I'm not watching."
 *
 * Why this earns a top-level slot: the left column's three entries form
 * one continuous line — inbox (what needs my decision now), tasks (where
 * work I've handed off stands), scheduled (things running with no
 * instruction from me at all). The first two already had a surface;
 * finding out what automation is doing on your behalf used to require
 * leaving the cockpit for an external tool.
 *
 * This used to live inside infrastructure, a tool-centric classification —
 * the cron engine genuinely is a capability in inventory. But this surface
 * doesn't ask "do I have the cron capability," it asks "how did today's
 * jobs actually run" — a daily production fact to scan, not one line in a
 * capability list.
 *
 * Where the data comes from: the list is sourced from the snapshot,
 * metadata-only. Bodies, run history, and write actions are all on-demand,
 * routed through a dedicated endpoint to the panel and then the
 * private-side tools. Bodies never enter the snapshot.
 */
export function CronDomain({ jobs, canWrite, onChanged }: {
  jobs: CronJobProjection[] | null;
  canWrite: boolean;
  onChanged: () => void;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<CronJobDetail | null>(null);
  const [creating, setCreating] = useState(false);
  // deep link: opening detail directly via a URL param — keeping
  // selection state in the address bar is the established practice in
  // this repo
  const [jobParam, setJobParam] = useParam("job");
  const open = selected ?? (jobParam || null);

  const actions = canWrite ? (
    <button type="button" className="oc-btn action-primary" onClick={() => setCreating(true)}>
      <Plus size={13} aria-hidden />新建定时任务
    </button>
  ) : undefined;

  const close = (): void => { setSelected(null); setJobParam(""); };

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="自动化" actions={actions} />
      <CronPanel jobs={jobs} onSelect={(id) => { setSelected(id); setJobParam(id); }} />

      {open && (
        <CronJobDrawer
          jobId={open}
          canWrite={canWrite}
          onClose={close}
          onChanged={onChanged}
          onEdit={(detail) => { setEditing(detail); close(); }}
        />
      )}
      {(creating || editing) && (
        <CronFormDrawer
          edit={editing}
          onClose={() => { setCreating(false); setEditing(null); }}
          onSaved={onChanged}
        />
      )}
    </section>
  );
}
