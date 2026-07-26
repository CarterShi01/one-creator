import { useEffect, useRef } from "react";

/**
 * 浮层的焦点纪律 —— 打开时把焦点搬进去,关闭时**搬回原处**,期间 Tab 不许跑出去。
 *
 * 原来抽屉(团队详情 / 基建详情)只做了 Esc 关闭:焦点还留在触发它的那一行上,
 * Tab 一按就跑到抽屉背后的表里去,读屏用户则完全不知道"刚才屏幕上多了一块东西"。
 * 而"关闭后焦点回到刚才那一行"是键盘操作能连贯的前提 —— 否则每关一次抽屉,
 * 焦点就掉回页面开头,人得重新 Tab 二十几下。
 *
 * 用法:`const ref = useFocusTrap<HTMLDivElement>(open, onClose)` 挂到浮层根节点。
 */
export function useFocusTrap<T extends HTMLElement>(
  open: boolean,
  onClose: () => void,
): React.RefObject<T | null> {
  const ref = useRef<T>(null);
  const restoreTo = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;

    restoreTo.current = document.activeElement as HTMLElement | null;

    const node = ref.current;
    // 优先聚焦第一个可操作元素;都没有就聚焦容器本身(需要 tabIndex={-1})
    const first = node?.querySelector<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    );
    (first ?? node)?.focus?.();

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key !== "Tab" || !ref.current) return;

      const focusable = Array.from(
        ref.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((el) => el.offsetParent !== null);
      if (focusable.length === 0) return;

      const firstEl = focusable[0];
      const lastEl = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === firstEl) {
        e.preventDefault();
        lastEl.focus();
      } else if (!e.shiftKey && document.activeElement === lastEl) {
        e.preventDefault();
        firstEl.focus();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      // 还回去。元素可能已经随数据刷新被卸载,所以要判一下还在不在文档里
      const target = restoreTo.current;
      if (target && document.contains(target)) target.focus();
    };
  }, [open, onClose]);

  return ref;
}
