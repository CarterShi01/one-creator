import { useCallback, useEffect, useState } from "react";

/**
 * 密度切换 —— 舒适 / 紧凑。
 *
 * 为什么是产品能力而不是偏好玩具:同一个座舱要在两种场景下被看
 * ——13" 笔记本上半屏开着、和 27" 外接屏上全屏铺开。固定一套尺寸必然在一端是错的:
 * 紧凑档在大屏上显得局促,舒适档在小屏上一屏放不下三条。
 * 专业控制台(Linear / GitHub / Jira)都给这个开关,不是因为炫技,是因为**屏幕尺寸不是常量**。
 *
 * 实现上只动 4px 网格的那三个 token 与水槽,不碰字号 —— 字号是可读性的地板,
 * 密度不该从可读性里借空间。
 */
const KEY = "oc-cockpit:density:v1";

export type Density = "comfortable" | "compact";

function read(): Density {
  try {
    return localStorage.getItem(KEY) === "compact" ? "compact" : "comfortable";
  } catch {
    return "comfortable";
  }
}

export function useDensity(): { density: Density; toggle: () => void } {
  const [density, setDensity] = useState<Density>(read);

  useEffect(() => {
    const root = document.documentElement;
    if (density === "compact") root.setAttribute("data-density", "compact");
    else root.removeAttribute("data-density");
    try {
      localStorage.setItem(KEY, density);
    } catch {
      /* 无痕模式:降级为本次会话有效 */
    }
  }, [density]);

  const toggle = useCallback(
    () => setDensity((d) => (d === "compact" ? "comfortable" : "compact")),
    [],
  );

  return { density, toggle };
}
