import { X } from "lucide-react";
import { HandTag, KindTag } from "./bits";
import { useFocusTrap } from "../../useFocusTrap";
import type { TeamPortal } from "../../types";
import type { Selection } from "./TeamPortalView";

/**
 * 详情抽屉(team-portal-ui.md §5)—— 任何镜头点任何节点,弹的都是这一份。
 *
 * 收敛到一个抽屉的意义:门户有四个镜头,如果每个镜头各配一套详情,同一个角色在四处
 * 长得不一样,人就得重新学四遍。**归属唯一,视角多个** —— 详情是归属那一份。
 */
export function DetailDrawer({
  portal,
  selection,
  onSelect,
  onClose,
  onNote,
}: {
  portal: TeamPortal;
  selection: Selection;
  onSelect: (s: Selection) => void;
  onClose: () => void;
  onNote?: (title: string) => void;
}) {
  // Esc 关闭 + 焦点搬进来 + Tab 不外逃 + 关闭后搬回刚才那一行(见 useFocusTrap)
  const trapRef = useFocusTrap<HTMLElement>(selection != null, onClose);

  if (!selection) return null;

  const role = selection.kind === "role" ? portal.roster.find((r) => r.name === selection.name) : undefined;
  const resource =
    selection.kind === "resource" ? portal.resources.find((r) => r.name === selection.name) : undefined;

  if (!role && !resource) return null;

  const title = role?.name ?? resource!.name;

  return (
    <aside className="oc-drawer" aria-label="详情" ref={trapRef} tabIndex={-1}>
      <header className="oc-drawer-head">
        <div className="min-w-0">
          <span className="oc-eyebrow">{role ? "角色" : "资源"}</span>
          <strong className="mono block truncate text-[15px]" style={{ color: "var(--ink)" }}>
            {title}
          </strong>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="oc-icon-btn grid flex-none place-items-center"
          aria-label="关闭详情"
          title="关闭 · Esc"
        >
          <X size={13} aria-hidden />
        </button>
      </header>

      <div className="oc-drawer-body">
        {role && (
          <>
            <Section title="做什么">
              <p className="m-0" style={{ color: "var(--ink-dim)" }}>
                {role.does || "—"}
              </p>
            </Section>

            <Section title="身份">
              <div className="flex flex-wrap items-center gap-1.5">
                <HandTag hand={role.hand} />
                <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                  {role.division}
                </span>
                {role.project && (
                  <span className="mono oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                    项目级 · {role.project}
                  </span>
                )}
                {role.is_orchestrator && (
                  <span className="oc-tag" style={{ borderColor: "var(--accent-dim)", color: "var(--accent)" }}>
                    ◆ 编排器
                  </span>
                )}
              </div>
            </Section>

            <Section title={`装备 · ${role.resource_count}`}>
              {role.resources.length === 0 ? (
                <p className="m-0" style={{ color: "var(--muted)" }}>
                  没有绑定任何资源(纯脑侧角色,或该补装备)
                </p>
              ) : (
                <div className="grid gap-2">
                  {role.resources.map((g) => (
                    <div key={g.kind} className="grid gap-1">
                      <KindTag kind={g.kind} />
                      <div className="flex flex-wrap gap-1.5">
                        {g.names.map((n) => (
                          <button
                            key={n}
                            type="button"
                            className="oc-chip mono"
                            onClick={() => onSelect({ kind: "resource", name: n })}
                          >
                            {n}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </>
        )}

        {resource && (
          <>
            <Section title="做什么">
              <p className="m-0" style={{ color: resource.does ? "var(--ink-dim)" : "var(--warn)" }}>
                {resource.does || "没有描述 —— 大脑无从判断该不该用它"}
              </p>
            </Section>

            <Section title="出处">
              <div className="flex flex-wrap items-center gap-1.5">
                <KindTag kind={resource.kind} />
                {resource.source ? (
                  <span className="mono oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                    {resource.source}
                  </span>
                ) : (
                  <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                    自建
                  </span>
                )}
                {resource.division && (
                  <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                    {resource.division}
                  </span>
                )}
              </div>
            </Section>

            <Section title={`被谁在用 · ${resource.consumers.length}`}>
              {resource.consumers.length === 0 ? (
                <p className="m-0" style={{ color: "var(--warn)" }}>
                  孤儿:没有任何角色 resolve 到它。合并、下线,或给它找个消费者。
                </p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {resource.consumers.map((c) => (
                    <button
                      key={c}
                      type="button"
                      className="oc-chip mono"
                      title={resource.inherited.includes(c) ? "经组级 binding 就近继承" : "角色直接持有"}
                      onClick={() => onSelect({ kind: "role", name: c })}
                    >
                      {resource.inherited.includes(c) ? "↳ " : ""}
                      {c}
                    </button>
                  ))}
                </div>
              )}
            </Section>
          </>
        )}

        <Section title="怎么改">
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
            真相在私域 <span className="mono">team/core/roster.yaml</span> 与{" "}
            <span className="mono">resources.yaml</span>。门户只读 —— 这里看到的绑定是私域
            selector 引擎 resolve 后的结果,公网侧永不复刻绑定逻辑。
          </p>
        </Section>

        {onNote && (
          <button type="button" className="oc-btn w-fit" onClick={() => onNote(`team · ${title}`)}>
            记一条到大脑
          </button>
        )}
      </div>
    </aside>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-1.5">
      <span className="oc-eyebrow">{title}</span>
      {children}
    </section>
  );
}
