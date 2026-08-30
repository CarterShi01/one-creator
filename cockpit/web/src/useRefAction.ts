import { useCallback } from "react";
import { cockpitRouteForRef, copyText, describeRef } from "./refs";
import { navigateWithParams } from "./url";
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
 * Three behaviors, depending on the reference: a Cockpit-owned semantic ref
 * navigates in place, HTTP(S) opens a new window, and a ref without a reading
 * surface copies the identifier and states plainly what it can be used for.
 * The latter isn't a fallback — the public
 * cockpit is read-only and its whole job is pointing the way, so handing
 * over the identifier is the entire thing this can do here, and it's made
 * into a clear action rather than a broken link.
 */
export function useRefAction(target: Ref): {
  internal: boolean;
  navigable: boolean;
  hint: string | null;
  go: () => void;
} {
  const toast = useToast();
  const { internal, navigable, hint } = describeRef(target);

  const go = useCallback(() => {
    const route = cockpitRouteForRef(target.href);
    if (route) {
      navigateWithParams(route);
      return;
    }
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

  return { internal, navigable, hint, go };
}
