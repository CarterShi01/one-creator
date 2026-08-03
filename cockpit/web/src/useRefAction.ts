import { useCallback } from "react";
import { copyText, describeRef } from "./refs";
import { useToast } from "./toast";
import type { Ref } from "./types";

/**
 * "到达现场"这个动作的唯一实现。
 *
 * 它被两处用:消息卡上的一等按钮,和决策队列里的 Enter 键。两处必须**做同一件事** ——
 * 键盘与鼠标给出不同结果是控制台里最难查的一类不信任感来源。
 *
 * 语义分两种(见 refs.ts):可导航的开新窗;语义引用则复制标识符并说清它能拿去干什么。
 * 后者不是降级方案 —— 公网座舱本来就只读、只指路,把标识符递到手上就是这里能做的全部,
 * 那就把它做成一个明确的动作,而不是一个坏掉的链接。
 */
export function useRefAction(target: Ref): {
  navigable: boolean;
  hint: string | null;
  go: () => void;
} {
  const toast = useToast();
  const { navigable, hint } = describeRef(target);

  const go = useCallback(() => {
    if (navigable) {
      window.open(target.href, "_blank", "noopener,noreferrer");
      return;
    }
    void copyText(target.href).then((ok) =>
      toast(
        ok
          ? {
              message: hint ? `已复制 ${target.href} —— ${hint}` : `已复制 ${target.href}`,
              tone: "ok",
              key: "copy-ref",
            }
          : {
              message: "复制失败 —— 浏览器拒绝了剪贴板,请手动选中卡上的引用",
              tone: "warn",
              key: "copy-ref",
            },
      ),
    );
  }, [navigable, target.href, hint, toast]);

  return { navigable, hint, go };
}
