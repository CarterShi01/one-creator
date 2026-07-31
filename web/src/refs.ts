import type { Ref } from "./types";

/**
 * 引用可达性 —— 座舱里"链接"这个词有两种完全不同的东西,必须分开:
 *
 *   · **可导航**:`https://…` —— 浏览器真能打开;
 *   · **语义引用**:`kanban://` `repo://` `memory://` `brain-mcp://` ——
 *     它们是给人/给手认路用的**标识符**,浏览器**打不开**。
 *
 * 原来两者一律渲染成 `<a href>`。点第二类会弹一个操作系统级的
 * "找不到打开此链接的应用" —— 这是**假链接**,比假按钮更伤:按钮至少长得像会有事发生,
 * 而链接的社会契约是"点了会到那里去"。契约一旦被破一次,后面所有链接都不再被点。
 *
 * 判据只认 http(s)。刻意不放宽到 mailto:/tel: 之类 —— 座舱里没有它们,
 * 而"放宽白名单"正是这类洞回来的路。
 */
export function isNavigable(href: string): boolean {
  return /^https?:\/\//i.test(href);
}

/** 引用的"种类"—— 用于给人一句话解释这串东西是什么、该拿去哪用。 */
export function refScheme(href: string): string | null {
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(href);
  return m ? m[1].toLowerCase() : null;
}

const SCHEME_HINT: Record<string, string> = {
  kanban: "看板卡号 —— 粘进控制面或告诉手",
  repo: "仓库内路径 —— 粘进编辑器或告诉手",
  memory: "记忆条目 —— 粘给大脑",
  "brain-mcp": "座舱工具名 —— 粘给手调用",
  // 座舱**刻意不渲染笔记正文**(action-plane §8.3):Obsidian 已经是最佳编辑器,
  // 在这里再造一个是重复且违背"不做编辑器"。所以这里只给钥匙,不假装能开门。
  notebook: "笔记路径 —— 在 Obsidian 里打开,或粘给 notebook-manager",
};

/** 一句话说明这条引用能拿去干什么;未知 scheme 返回 null(不硬编内容)。 */
export function refHint(href: string): string | null {
  const s = refScheme(href);
  return s ? (SCHEME_HINT[s] ?? null) : null;
}

/**
 * 复制到剪贴板。
 *
 * `navigator.clipboard` 在非安全上下文(http:// 且非 localhost)**不存在** ——
 * 而这个面板的部署形态恰恰是"明文 HTTP 放在 nginx 后面",所以必须有回退,
 * 否则一到真环境按钮就静默失效。回退用一次性 textarea + execCommand。
 */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* 落到下面的回退 */
  }

  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

/** 引用的显示文本 + 该给出的动作语义,集中在一处,免得每个调用方各判一遍。 */
export function describeRef(ref: Ref): {
  navigable: boolean;
  /** 按钮/链接上该写什么 */
  verb: string;
  hint: string | null;
} {
  const navigable = isNavigable(ref.href);
  return {
    navigable,
    verb: navigable ? "打开" : "复制引用",
    hint: navigable ? null : refHint(ref.href),
  };
}
