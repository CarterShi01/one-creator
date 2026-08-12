import type { Ref } from "../types";
import { copyText, describeRef } from "../refs";
import { useToast } from "../toast";

/**
 * A reference: rendered as a link only when navigable, and as a copy
 * button otherwise.
 *
 * Everything used to render as an anchor tag, so a semantic reference
 * would pop a system-level "no application found" dialog on click. A
 * link's social contract is that clicking takes you there; break that
 * once and every subsequent link stops getting clicked.
 *
 * When not navigable, this offers an honest action instead: copying the
 * identifier to the clipboard, with a hint stating plainly what it can be
 * used for (paste to a hand, paste into the control surface). The cockpit
 * is read-only on the public side, and pointing the way is already its
 * primary job — so this makes pointing the way feel like an action, not a
 * broken link.
 */
export function RefLink({ refItem }: { refItem: Ref }) {
  const toast = useToast();
  const { navigable, hint } = describeRef(refItem);

  if (navigable) {
    return (
      <a
        href={refItem.href}
        target="_blank"
        rel="noopener noreferrer"
        className="oc-ref oc-ref-link mono"
        title={`打开 ${refItem.href}`}
      >
        <span className="truncate">{refItem.label}</span>
        <span aria-hidden className="oc-ref-affordance">
          ↗
        </span>
      </a>
    );
  }

  return (
    <button
      type="button"
      className="oc-ref oc-ref-copy mono"
      title={hint ? `${refItem.href} —— ${hint}` : refItem.href}
      onClick={() => {
        void copyText(refItem.href).then((ok) =>
          toast(
            ok
              ? { message: `已复制 ${refItem.href}`, tone: "ok", key: "copy-ref" }
              : {
                  message: "复制失败 —— 浏览器拒绝了剪贴板,请手动选中卡上的引用",
                  tone: "warn",
                  key: "copy-ref",
                },
          ),
        );
      }}
    >
      <span className="truncate">{refItem.label}</span>
      <span aria-hidden className="oc-ref-affordance">
        ⧉
      </span>
    </button>
  );
}
