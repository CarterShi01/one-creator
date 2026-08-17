import { useState } from "react";
import { DeskBrowser } from "./desk/DeskBrowser";
import type { CockpitSnapshot } from "../types";

/**
 * Central Desk: the principal's file space under Storage custody.
 *
 * This page used to be a bare directory listing with no sense of place — a
 * tree of names with nothing saying which part of the storage plane you were
 * standing in. The Storage Catalog already partitions this space semantically
 * (`project.docs`, `project.notes`, `project.resources`, `work.unit`), and
 * those names are the difference between "a folder called docs" and "the
 * project documentation store, owned by Resources, backed by durable git".
 *
 * The zones below are navigation shortcuts, not a second source of truth: each
 * simply anchors the browser at the prefix that catalog entry resolves to. The
 * physical layout stays declared in one place, `storage/core/layout.yaml`.
 */

const ZONES: { key: string; label: string; path: string; hint: string }[] = [
  { key: "root", label: "全部", path: "", hint: "Desk 根：这个 principal 的完整文件空间" },
  {
    key: "projects",
    label: "项目",
    path: "projects",
    hint: "按项目分区的资料区（project.docs / notes / resources）",
  },
  {
    key: "inbox",
    label: "收件",
    path: "inbox",
    hint: "尚未归位的入站文件",
  },
];

export function DeskDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  const [zone, setZone] = useState(ZONES[0]);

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

      <div className="oc-lensbar" role="tablist" aria-label="存储分区">
        <div className="flex flex-wrap gap-1.5">
          {ZONES.map((item) => (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={zone.key === item.key}
              className="oc-lens"
              title={item.hint}
              onClick={() => setZone(item)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {/* remounting on zone change resets the browser's cursor to the new root,
          rather than carrying a relative path into a tree that may not have it */}
      <DeskBrowser key={zone.key} rootPath={zone.path} desk={snapshot.desk} />
    </section>
  );
}
