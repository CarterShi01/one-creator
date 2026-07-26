import { useEffect, useState } from "react";

/**
 * 会自己走的时钟。
 *
 * 为什么需要:`freshness()` 是在 render 时算的纯函数,而顶栏那个"19 小时前"只有在
 * 组件重渲染时才会变。离线模式下 `useSnapshot` 直接 `return` 掉了轮询定时器,
 * 于是**新鲜度指示器自己会过期** —— 它永远停在页面打开的那一刻,却装作是现在。
 * 一个专门用来回答"这数据新不新"的东西自己不新,是这块界面里最讽刺的一处。
 */
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}

const ABS = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/**
 * 绝对时间。相对时间("3 小时前")适合扫一眼,但**做决定时需要绝对值**
 * ——"那是今早的那次部署之前还是之后",相对时间答不了。两者要一起给,不是二选一。
 */
export function absoluteTime(iso: string): string {
  const ts = Date.parse(iso);
  return Number.isNaN(ts) ? "时间未知" : ABS.format(new Date(ts));
}
