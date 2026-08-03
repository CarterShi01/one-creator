import { createContext, useContext } from "react";

/**
 * Toast 的**上下文与类型**单独成文件。
 *
 * 不是洁癖:`Toast.tsx` 同时导出组件(ToastHost)与非组件(useToast)时,
 * Vite 的 Fast Refresh 会整个模块失效 —— 改一行 toast 样式就得刷新整页,
 * 顺手把正在调试的 UI 状态全清掉。react-refresh 的规则("一个文件只导出组件")
 * 是有实际代价的,不是风格建议。
 */
export type ToastTone = "info" | "ok" | "warn" | "crit";

export interface ToastInput {
  message: string;
  tone?: ToastTone;
  /** 就地撤销/跳转。点完即关。 */
  action?: { label: string; onAct: () => void };
  /** 默认:带动作 7s(够读完并点),不带动作 3.2s。 */
  timeoutMs?: number;
  /**
   * 同一 key 的 toast 互相顶替而不是排队 —— 连按五次 `e` 应该看到一条计数在跳,
   * 不是五条一样的条子糊满屏幕。
   */
  key?: string;
}

export const ToastCtx = createContext<(t: ToastInput) => void>(() => {});

/** 发一条 toast。任何组件都能调,不需要 props 透传。 */
export function useToast(): (t: ToastInput) => void {
  return useContext(ToastCtx);
}
