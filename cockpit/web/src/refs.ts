import type { Ref } from "./types";

/**
 * Reference navigability. "Link" means two entirely different things in the
 * cockpit, and they must be kept apart: navigable ones a browser can
 * actually open, and semantic references — identifiers meant for a person
 * or hand to recognize, which a browser cannot open at all.
 *
 * Both used to render as an anchor tag. Clicking the second kind popped an
 * OS-level "no application found to open this link" dialog — a fake link,
 * worse than a fake button: a button at least looks like it might do
 * something, while a link's social contract is "clicking this takes you
 * there." Break that contract once and every subsequent link stops getting
 * clicked.
 *
 * The criterion recognizes only http(s), deliberately not widened to other
 * schemes like mailto or tel — none exist in the cockpit, and widening an
 * allowlist is exactly how this class of bug returns.
 */
export function isNavigable(href: string): boolean {
  return /^https?:\/\//i.test(href);
}

/**
 * A cockpit-internal action reference.
 *
 * A third kind, distinct from both of the others: not navigable, and also
 * not a key meant to be carried elsewhere — it names an action the cockpit
 * can execute right now, itself.
 *
 * Without distinguishing it, something ugly happens: navigability check
 * fails, it falls into the semantic-reference branch, and renders as
 * "copy reference." The primary action on an exception-first queue (and its
 * Enter-key shortcut) becomes copying an unusable string to the clipboard.
 * This was the actual state of things once these action references first
 * started appearing.
 *
 * Returns null when it is not an internal action, falling back to the
 * original two-way split.
 */
export interface CockpitBoardAction {
  /** unblock/reassign, matching the board actions closed set with its
   *  prefix stripped. (priority was removed as of this writing.) */
  action: string;
  board: string;
  cardId: string;
}

export function parseCockpitBoardAction(href: string): CockpitBoardAction | null {
  if (!/^cockpit:\/\//i.test(href)) return null;
  let url: URL;
  try {
    url = new URL(href);
  } catch {
    return null;
  }
  if (url.hostname !== "board") return null;
  const action = url.pathname.replace(/^\/+/, "");
  const board = url.searchParams.get("board");
  const cardId = url.searchParams.get("card");
  // any of the three missing makes the whole thing unrecognized — assembling
  // a guessed board id is exactly the silent drift this is meant to avoid
  if (!action || !board || !cardId) return null;
  return { action, board, cardId };
}

/** The reference's kind, used to give a one-line explanation of what this
 string is and where it belongs. */
export function refScheme(href: string): string | null {
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(href);
  return m ? m[1].toLowerCase() : null;
}

const SCHEME_HINT: Record<string, string> = {
  kanban: "看板卡号 —— 粘进控制面或告诉手",
  repo: "仓库内路径 —— 粘进编辑器或告诉手",
  work: "Storage Work Unit 路径 —— 粘给大脑或手",
  memory: "记忆条目 —— 粘给大脑",
  "project-memory": "项目记忆目录路径 —— 粘给大脑或手",
  resource: "共享资源路径 —— 粘给大脑或手",
  "oc-app": "OC App 稳定引用 —— 粘给手调用",
  // the cockpit deliberately does not render note bodies: the external
  // editor is already the best tool for that, and rebuilding one here would
  // be redundant and break the no-editor-in-the-cockpit rule — so this
  // gives only the key, never pretending it can open the door
  notebook: "Notebook Authority 路径 —— 在 Obsidian 里打开，或交给 Notebook 园丁/编辑能力",
};

/** A one-line explanation of what this reference is for; an unknown scheme
 returns null rather than a hardcoded guess. */
export function refHint(href: string): string | null {
  const s = refScheme(href);
  return s ? (SCHEME_HINT[s] ?? null) : null;
}

/**
 * Copies to the clipboard.
 *
 * The clipboard API does not exist in a non-secure context (plain HTTP,
 * not localhost) — and this panel's actual deployment shape is exactly
 * that: plain HTTP behind a reverse proxy. Without a fallback, the button
 * would silently do nothing in the real deployment. The fallback uses a
 * throwaway textarea plus the older copy command.
 */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* falls through to the fallback below */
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

/** A reference's display text plus its intended action semantics, kept in
 one place so every caller does not have to re-derive it. */
export function describeRef(ref: Ref): {
  navigable: boolean;
  /** What a button or link should say. */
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
