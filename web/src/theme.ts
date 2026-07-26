import { useCallback, useEffect, useState } from "react";

/**
 * 主题 —— 三态:`null` = 跟随系统 · `"light"` · `"dark"`。
 *
 * 原来主题是 Shell 里一个裸 `useState`,**刷新即丢**:一个每天要开十几次的面板,
 * 每次都退回"跟随系统",于是这个按钮实际上只在当前这一屏有效 —— 它不是设置,是玩具。
 *
 * 首屏闪烁由 index.html 里的内联脚本负责(它在 React 挂载前就把 data-theme 打上去);
 * 这里只负责运行时的读写与跨标签页同步。两处共用同一个 KEY,改名要一起改。
 */
const KEY = "oc-cockpit:theme:v1";

export type Theme = "dark" | "light" | null;

function read(): Theme {
  try {
    const v = localStorage.getItem(KEY);
    return v === "dark" || v === "light" ? v : null;
  } catch {
    return null;
  }
}

function systemTheme(): "dark" | "light" {
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function useTheme(): { theme: Theme; toggle: () => void; reset: () => void } {
  const [theme, setTheme] = useState<Theme>(read);

  useEffect(() => {
    const root = document.documentElement;
    if (theme) root.setAttribute("data-theme", theme);
    else root.removeAttribute("data-theme");

    try {
      if (theme) localStorage.setItem(KEY, theme);
      else localStorage.removeItem(KEY);
    } catch {
      /* 无痕模式:降级为"本次会话有效",不该因此报错 */
    }
  }, [theme]);

  // 同一个人开着两个标签页时,主题该是一致的 —— 否则会以为其中一个坏了
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === KEY) setTheme(read());
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const toggle = useCallback(() => {
    // 跟随系统时,首次点击要翻到系统的**反面**,否则看起来像没反应
    setTheme((t) => ((t ?? systemTheme()) === "light" ? "dark" : "light"));
  }, []);

  const reset = useCallback(() => setTheme(null), []);

  return { theme, toggle, reset };
}
