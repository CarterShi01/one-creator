import { DeskBrowser } from "./desk/DeskBrowser";
import type { CockpitSnapshot } from "../types";

/**
 * Central Desk: the principal's own file space under Storage custody.
 *
 * What lives here is what has **not been filed** — loose inbound files — and
 * what is **common**, belonging to no particular project. That definition is
 * the whole point of the surface, and it is also what keeps it out of the
 * project workspace: a project's own material is its memory and its work
 * units, addressed by project under the Memory authority, not a folder in
 * someone's Desk.
 *
 * An earlier revision of this page carried zone tabs — 全部 / 项目 / 收件 —
 * anchoring the browser at `projects/` and `inbox/` prefixes. Both were
 * invented. The Desk authority enforces no directory convention whatsoever
 * (`desk.files` is `arbitrary-files` over a principal-scoped root), so those
 * tabs asserted a structure that does not exist, and the 项目 one additionally
 * contradicted what Desk is for. A flat space gets a flat browser; the
 * breadcrumb, search and sort carry the navigation instead.
 */
export function DeskDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  return (
    <section className="oc-page">
      <header className="oc-page-head">
        <div>
          <span className="oc-eyebrow">中心存储</span>
          <h1>Central Desk</h1>
        </div>
      </header>
      <p className="oc-muted">
        {snapshot.desk === null
          ? "Desk Authority 不可达。"
          : `${snapshot.desk.root_ref}${snapshot.desk.truncated ? "（索引已截断，目录内容按需读取）" : ""}`}
      </p>
      <p className="oc-muted">
        放未整理的与 common 文件。属于某个项目的东西不放这里 —— 那是项目记忆与 Work Unit 的位置。
      </p>

      <DeskBrowser desk={snapshot.desk} />
    </section>
  );
}
