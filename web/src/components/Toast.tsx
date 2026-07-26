import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { X } from "lucide-react";
import { ToastCtx, type ToastInput, type ToastTone } from "../toast";

/**
 * Toast + 屏幕阅读器播报 —— 座舱唯一的"瞬时反馈"通道。
 *
 * 为什么必须有:甲板的核心动词是"消掉"。按一下 `e`,卡片瞬间消失,原来的唯一提示是
 * 筛选栏末尾一行小字从"已消掉 1"变成"已消掉 2" —— **破坏性操作 + 零反馈 + 撤销藏在快捷键里**。
 * 人不会去读那行小字,于是每次误消都变成一次"刚才那条哪去了"的恐慌。
 *
 * 两件事一起做,因为它们是同一件事的两种分辨率(给眼睛 / 给耳朵):
 *   · 视觉:右下角浮一条,带**就地撤销**按钮 —— 撤销必须在犯错的地方,不能在别处;
 *   · 听觉:`aria-live="polite"` 区把同一句话播出去。全站原本 0 个 aria-live,
 *     意味着整套 j/k/e/s/u 键盘流对读屏用户**完全无声**。
 *
 * 自限:toast 只报告**已经发生**的事,不承载操作入口(除撤销)。它不是通知中心。
 */

interface ToastRecord extends ToastInput {
  id: number;
  bornAt: number;
}

const TONE_FG: Record<ToastTone, string> = {
  info: "var(--ink)",
  ok: "var(--ok)",
  warn: "var(--warn)",
  crit: "var(--crit)",
};

export function ToastHost({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastRecord[]>([]);
  const seq = useRef(0);

  const push = useCallback((input: ToastInput) => {
    seq.current += 1;
    const rec: ToastRecord = { ...input, id: seq.current, bornAt: Date.now() };
    setItems((prev) => {
      // 同 key 顶替:保持"一条在跳"而不是"一摞在堆"
      const rest = input.key ? prev.filter((t) => t.key !== input.key) : prev;
      // 最多三条:再多就不是反馈,是遮挡
      return [...rest, rec].slice(-3);
    });
  }, []);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // 一个统一的 250ms 心跳来收割过期项,而不是每条 toast 各挂一个 setTimeout
  // —— 后者在"同 key 顶替"时会留下打在已卸载 id 上的孤儿定时器。
  useEffect(() => {
    if (items.length === 0) return;
    const timer = setInterval(() => {
      const now = Date.now();
      setItems((prev) =>
        prev.filter((t) => now - t.bornAt < (t.timeoutMs ?? (t.action ? 7000 : 3200))),
      );
    }, 250);
    return () => clearInterval(timer);
  }, [items.length]);

  const value = useMemo(() => push, [push]);

  return (
    <ToastCtx.Provider value={value}>
      {children}

      {/* 播报区与视觉区分离:视觉区有动画和布局,读屏只要那句话。
          role=status(= polite)不打断当前朗读 —— 分诊是低风险动作,不该抢话。 */}
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {items.length > 0 ? items[items.length - 1].message : ""}
      </div>

      {/* 视觉区**不加** aria-hidden:里面有"撤销"按钮,把可聚焦元素藏起来是 a11y 的硬错。
          它不是 live region,所以读屏不会重复念 —— 播报由上面那块负责。 */}
      <div className="oc-toast-host">
        {items.map((t) => (
          <div key={t.id} className="oc-toast">
            <span className="min-w-0 flex-1" style={{ color: TONE_FG[t.tone ?? "info"] }}>
              {t.message}
            </span>
            {t.action && (
              <button
                type="button"
                className="oc-toast-action"
                onClick={() => {
                  t.action?.onAct();
                  dismiss(t.id);
                }}
              >
                {t.action.label}
              </button>
            )}
            <button
              type="button"
              className="oc-toast-close"
              aria-label="关闭提示"
              onClick={() => dismiss(t.id)}
            >
              <X size={12} aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
