import { useCallback } from "react";
import { copyText, describeRef } from "./refs";
import { useToast } from "./toast";
import type { Ref } from "./types";

/**
 * The single implementation of "go to the scene."
 *
 * Used in two places: the message card's primary button, and the decision
 * queue's Enter key. Both must do exactly the same thing — keyboard and
 * mouse giving different results is one of the hardest kinds of distrust
 * to debug in a console.
 *
 * Two behaviors, depending on the reference: a navigable one opens a new
 * window; a semantic reference copies the identifier and states plainly
 * what it can be used for. The latter isn't a fallback — the public
 * cockpit is read-only and its whole job is pointing the way, so handing
 * over the identifier is the entire thing this can do here, and it's made
 * into a clear action rather than a broken link.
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
