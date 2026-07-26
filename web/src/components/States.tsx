import { Check, Search, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/**
 * 空 / 错 / 加载 三态的唯一实现。
 *
 * 原来它们散在六七个地方各写各的:有的用 `.oc-surface`、有的用内联 style;
 * 文案有"没有匹配的项目""没有匹配的条目""没有匹配的能力原子""体检无异常 ✓"。
 * 三态是**产品里出现频率最高的界面**(数据没来、搜不到、都处理完了),
 * 每处各长一副样子,人就没法建立"这是什么情况"的条件反射。
 *
 * 三态各有各的语气,这不是统一样式就完事:
 *   · **空 ≠ 错**。"搜不到"是我搜窄了,"都处理完了"是好消息 —— 后者必须长得像奖励;
 *   · **错要给因由与出路**,不能只有一个红叹号;
 *   · **加载要占住最终布局的位置**,否则内容一到位整页跳一下(CLS)。
 */

type Tone = "neutral" | "good" | "bad";

const TONE_COLOR: Record<Tone, string> = {
  neutral: "var(--muted)",
  good: "var(--ok)",
  bad: "var(--warn)",
};

export function EmptyState({
  title,
  hint,
  tone = "neutral",
  icon,
  action,
}: {
  title: string;
  hint?: string;
  tone?: Tone;
  icon?: LucideIcon;
  action?: ReactNode;
}) {
  const Icon = icon ?? (tone === "good" ? Check : tone === "bad" ? TriangleAlert : Search);
  return (
    <div className="oc-state" role="status">
      <Icon size={16} aria-hidden style={{ color: TONE_COLOR[tone] }} className="mt-[1px] flex-none" />
      <div className="min-w-0">
        <p className="m-0" style={{ color: tone === "neutral" ? "var(--ink-dim)" : TONE_COLOR[tone] }}>
          {title}
        </p>
        {hint && (
          <p className="mt-1 mb-0 text-xs" style={{ color: "var(--muted)" }}>
            {hint}
          </p>
        )}
      </div>
      {action && <div className="ml-auto flex-none">{action}</div>}
    </div>
  );
}

/**
 * 列表骨架 —— 用**最终布局的形状**占位,不是一个转圈。
 * 转圈只说"在等",骨架还顺带说"等来的是一张表还是几张卡",人于是不必重新定位视线。
 */
export function ListSkeleton({ rows = 5, height = 34 }: { rows?: number; height?: number }) {
  return (
    <div className="grid gap-1.5" aria-busy="true" aria-label="加载中">
      {Array.from({ length: rows }, (_, i) => (
        <div
          key={i}
          className="oc-skeleton"
          style={{ height, animationDelay: `${i * 60}ms` }}
        />
      ))}
    </div>
  );
}
