import type { Severity } from "./types";

/** severity → 语义色(§5)。语义色 ≠ accent,不混用。 */
export const SEVERITY_COLOR: Record<Severity, { fg: string; ghost: string }> = {
  critical: { fg: "var(--crit)", ghost: "var(--crit-ghost)" },
  high: { fg: "var(--warn)", ghost: "var(--warn-ghost)" },
  info: { fg: "var(--accent)", ghost: "var(--accent-ghost)" },
  ok: { fg: "var(--ok)", ghost: "var(--ok-ghost)" },
};

/**
 * severity → 人话。
 *
 * 原来卡上直接渲染 `{severity}`,于是一屏中文界面里摆着 `critical` `high` `info` `ok`
 * 四个英文小写单词 —— 那是**内部枚举值泄漏到产品面**。枚举是给代码看的,
 * 标签是给人看的;两者同名只是巧合,不是理由。
 *
 * 措辞刻意用"要做什么"而不是"有多严重":severity 在这套系统里的真实含义是
 * **它要不要现在占用你**,而不是灾难等级。"拦住你了 / 该看一眼 / 知会 / 已好"
 * 比"严重/高/信息/正常"更贴近创始人做决定时的那一问。
 */
export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "拦住你了",
  high: "该看一眼",
  info: "知会",
  ok: "已好",
};

/** 读屏与 tooltip 用的长解释 —— 标签只有三四个字,长度不够承载"为什么"。 */
export const SEVERITY_HINT: Record<Severity, string> = {
  critical: "拦住你了:有硬门等你放行,不处理就卡在原地",
  high: "该看一眼:已经出问题,但还没把路堵死",
  info: "知会:该收拾的存量,不急于此刻",
  ok: "已好:仅作确认,无需动作",
};
