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
 * 「定时」频道 —— 回答 **「系统在我不看的时候自己在干什么」**。
 *
 * ## 为什么它值一个一级位
 *
 * 左栏三项是同一个方向上的三段:收件箱(现在要我决什么)→ 运行(我交出去的活跑到哪了)
 * → 定时(**我没交待、它自己在跑的**)。前两项此前都有面,唯独第三项没有 ——
 * 创始人要知道自动化在替自己干什么,得离开座舱去 Hermes WebUI。
 *
 * 它此前挂在「基础设施」里(`InfraDomain`),那是**工具视角**的归类:cron 引擎确实是
 * 一项能力存量。但这一面看的不是"我有没有 cron 这项能力",是"今天这几个 job 跑成了什么样"
 * —— 那是每天要扫的产能事实,不是能力清单里的一行。
 *
 * ## 数据从哪来
 *
 * 列表来自快照(`snapshot.cron`,metadata-only)。正文、运行历史、写动作全是**按需**的,
 * 走 `/api/cron/*` → panel → brain-mcp `cron_*` 工具。正文永不进快照,理由见 `contract/cron.ts`。
 */
export function CronDomain({ jobs, canWrite, onChanged }: {
  jobs: CronJobProjection[] | null;
  canWrite: boolean;
  onChanged: () => void;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<CronJobDetail | null>(null);
  const [creating, setCreating] = useState(false);
  // 深链:`?v=cron&job=<id>` 直接开详情。选中态住地址栏是本仓的既定做法。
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
      <DomainHeading title="定时" actions={actions} />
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
