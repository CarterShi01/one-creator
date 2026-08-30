import { DeskBrowser } from "./desk/DeskBrowser";
import type { DeskPage } from "../../../contract/experience";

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
export function DeskDomain({ page, embedded = false }: { page: DeskPage; embedded?: boolean }) {
  return (
    <section className="oc-page">
      <header className="oc-page-head">
        <div>
          <span className="oc-eyebrow">中心存储</span>
          {embedded ? <h2 className="m-0 text-base font-semibold">文件</h2> : <h1>文件</h1>}
        </div>
      </header>
      <p className="oc-muted">
        {page.desk === null
          ? "项目资料源暂不可达。"
          : `${page.desk.root_ref}${page.desk.truncated ? "（索引已截断，目录内容按需读取）" : ""}`}
      </p>
      <p className="oc-muted">
        这里存放尚未整理的收件与公共文件。属于某个项目的资料，应回到项目的记忆与工作项中。
      </p>

      <DeskBrowser desk={page.desk} />
    </section>
  );
}
