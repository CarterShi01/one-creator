import type { ReactNode } from "react";

/** 三真相域共用的小件:域标题 / 无关注项提示 / 元信息 chip。 */

/**
 * 页面标题。**只有名词,不带副标题** —— 副标题那一句往往是设计文档里的措辞
 * ("默认只显示需要你的;其余进展开"),对第一天的人有用,对天天用的人是噪声。
 * 行为该由界面本身说清楚,不靠旁白。
 *
 * `actions` 给右侧操作区(平台控制台的标准版式:左标题、右动作)。
 */
export function DomainHeading({ title, actions }: { title: string; actions?: ReactNode }) {
  return (
    <div className="oc-page-head">
      <h1 className="oc-page-title">{title}</h1>
      {actions}
    </div>
  );
}

export function EmptyNotice({ text }: { text: string }) {
  return (
    <p
      className="m-0 max-w-[980px] rounded-[10px] border px-3 py-2.5"
      style={{ borderColor: "var(--line)", background: "var(--panel2)", color: "var(--muted)" }}
    >
      {text}
    </p>
  );
}

export function Chip({ children }: { children: ReactNode }) {
  return (
    <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
      {children}
    </span>
  );
}
