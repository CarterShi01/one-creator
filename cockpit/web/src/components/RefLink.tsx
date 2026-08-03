import type { Ref } from "../types";
import { copyText, describeRef } from "../refs";
import { useToast } from "../toast";

/**
 * 引用件 —— **可导航的才渲染成链接**,不可导航的渲染成"复制"按钮。
 *
 * 原来一律 `<a href>`,于是 `kanban://one-creator/305` 这种语义引用点下去
 * 会弹一个系统级"找不到应用"的框(见 refs.ts 的长注释)。链接的社会契约是
 * "点了会到那里去";破一次,之后所有链接都不再被点。
 *
 * 不可导航时给的是一个如实的动作:把标识符放进剪贴板,并**说清它能拿去干什么**
 * (`refHint`:粘给手 / 粘进控制面)。座舱在公网只读,指路本来就是它的一等职责,
 * 那就把指路做得像个动作,而不是像个坏掉的链接。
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
