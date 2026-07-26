import type { Ref } from "../types";

/** 引用链接(证据在哪 / 操作在哪)——等宽显示,便于扫 id 与路径。 */
export function RefLink({ refItem }: { refItem: Ref }) {
  return (
    <a
      href={refItem.href}
      className="mono truncate underline-offset-2 hover:underline"
      style={{ color: "var(--ink-dim)" }}
      title={refItem.href}
    >
      {refItem.label}
    </a>
  );
}
