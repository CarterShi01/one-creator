import { Fragment, type ReactNode } from "react";

/**
 * 把命中的那几个字标出来。
 *
 * 为什么必要:搜索框只做**过滤**而不做**高亮**时,人拿到的是"这 6 条里有你要的东西",
 * 但还得自己在每行里再找一遍那个词落在哪 —— 尤其当命中发生在被截断的"职责/描述"列里,
 * 屏幕上甚至看不到它。过滤回答"哪些行",高亮回答"为什么是这行";只做前者等于做了一半。
 */
export function Highlight({ text, query }: { text: string; query: string }): ReactNode {
  const q = query.trim();
  if (!q || !text) return text;

  // 正则元字符必须转义 —— 搜索框是用户输入,一个 `(` 就能把整张表炸成空白
  const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const parts = text.split(new RegExp(`(${escaped})`, "ig"));
  if (parts.length === 1) return text;

  return (
    <>
      {parts.map((p, i) =>
        p.toLowerCase() === q.toLowerCase() ? (
          <mark key={i} className="oc-mark">
            {p}
          </mark>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        ),
      )}
    </>
  );
}
