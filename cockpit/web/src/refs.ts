import type { Ref } from "./types";

/**
 * A Cockpit-native destination compiled from a stable semantic reference.
 *
 * Authorities deliberately exchange refs instead of browser URLs.  The
 * browser is the one place qualified to turn those refs into a view position;
 * doing it here keeps cards, queues and object pages from each growing a
 * slightly different parser.
 */
export type CockpitRefRoute = Record<string, string>;

// Same-site URLs may arrive from data authorities. Accept only state that is
// owned by the Cockpit navigation contract: an internal link is not an
// escape hatch for silently introducing a second, unreviewed URL API.
const INTERNAL_ROUTE_PARAMS = new Set([
  "v", "kind", "obj", "ptab", "task", "doc", "intent", "note", "msg",
  "act", "f", "mode", "q", "dim", "group", "area", "workbench",
  "session", "project", "origin", "lane", "knowledge", "assistant",
  "assistant_session", "system", "source", "sel", "lens", "division",
  "seed", "job", "axis", "bucket", "runtime_resource", "role_surface",
  "role_ref", "desk_path",
]);
const INTERNAL_ENUMS: Record<string, ReadonlySet<string>> = {
  v: new Set(["home", "assistant", "workbench", "map", "memory", "onboarding"]),
  kind: new Set(["goals", "projects", "team", "infra"]),
  ptab: new Set(["overview", "intent", "memory", "work"]),
  knowledge: new Set(["memory", "notebook"]),
  assistant: new Set(["chat", "automation", "capabilities"]),
  workbench: new Set(["center", "execution"]),
  system: new Set(["connections", "files", "health", "map"]),
  act: new Set(["all", "decide", "know", "noise"]),
  mode: new Set(["list", "queue"]),
};

function hasControlCharacter(value: string): boolean {
  return [...value].some((character) => {
    const code = character.charCodeAt(0);
    return code <= 31 || code === 127;
  });
}

function validInternalEntry(key: string, value: string): boolean {
  return INTERNAL_ROUTE_PARAMS.has(key)
    && value.length <= 2048
    && !hasControlCharacter(value)
    && (!INTERNAL_ENUMS[key] || INTERNAL_ENUMS[key].has(value));
}

function decoded(value: string): string {
  try { return decodeURIComponent(value); } catch { return value; }
}

function semanticSegment(raw: string): string | null {
  const value = decoded(raw).trim();
  return value && value.length <= 256 && !/[/\\?#]/.test(value) && !hasControlCharacter(value) ? value : null;
}

function semanticPath(raw: string): string | null {
  const value = decoded(raw).trim();
  if (!value || value.length > 2048 || /[\\?#]/.test(value) || hasControlCharacter(value)) return null;
  return value.split("/").every((part) => part && part !== "." && part !== "..") ? value : null;
}

function routeObject(kind: string, id: string, extra?: CockpitRefRoute): CockpitRefRoute | null {
  const safeId = semanticSegment(id);
  if (!safeId) return null;
  return { v: "map", kind, obj: `${kind === "projects" ? "project" : kind}:${safeId}`, ...extra };
}

/** Resolve only explicit, stable schemes. Never infer a destination from prose. */
export function cockpitRouteForRef(href: string): CockpitRefRoute | null {
  const value = href.trim();
  if (!value) return null;

  // Same-site links emitted by an authority are real internal navigation,
  // not clipboard-only semantic refs.  Keeping only their query also avoids
  // accepting an arbitrary path as an application route.
  if (value === "/" || value.startsWith("/?")) {
    try {
      const url = new URL(value, "http://cockpit.local");
      const route = Object.fromEntries(
        [...url.searchParams.entries()].filter(([key, entry]) => validInternalEntry(key, entry)),
      );
      return url.searchParams.size === Object.keys(route).length ? route : null;
    } catch { return null; }
  }

  let match = /^cockpit:\/\/(?:inbox|today)\/?$/i.exec(value);
  if (match) return { v: "home" };

  match = /^project:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match) return routeObject("projects", match[1]);

  match = /^area:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match) {
    const id = semanticSegment(match[1]);
    return id && id.toLowerCase() !== "index"
      ? { v: "map", kind: "goals", obj: `area:${id}` } : null;
  }

  match = /^goal:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match) {
    const id = semanticSegment(match[1]);
    return id && !["index", "focus", "objects"].includes(id.toLowerCase())
      ? { v: "map", kind: "goals", obj: `goal:${id}` } : null;
  }

  match = /^task:\/\/([^/?#]+)\/([^/?#]+)(?:[?#].*)?$/i.exec(value);
  if (match) {
    const task = semanticSegment(match[2]);
    return task ? routeObject("projects", match[1], { ptab: "work", task }) : null;
  }

  // kanban://<project>/<board>/<card> (some older refs omit <board>).
  match = /^kanban:\/\/([^/?#]+)\/([^/?#]+)(?:\/([^/?#]+))?(?:[?#].*)?$/i.exec(value);
  if (match) {
    const task = semanticSegment(match[3] ?? match[2]);
    return task ? routeObject("projects", match[1], { ptab: "work", task }) : null;
  }

  match = /^memory:\/\/project\/([^/?#]+)\/?$/i.exec(value);
  if (match) return routeObject("projects", match[1], {
    ptab: "memory", doc: value,
  });

  match = /^project-memory:\/\/([^/?#]+)\/(.+)$/i.exec(value);
  if (match && semanticPath(match[2])) return routeObject("projects", match[1], {
    ptab: "memory", doc: value,
  });

  match = /^notebook:\/\/(.+)$/i.exec(value);
  if (match) {
    const path = semanticPath(match[1]);
    return path ? { v: "memory", knowledge: "notebook", note: path } : null;
  }

  match = /^desk:\/\/(.*)$/i.exec(value);
  if (match) {
    if (!match[1]) return { v: "onboarding", system: "files" };
    const path = semanticPath(match[1]);
    return path ? { v: "onboarding", system: "files", desk_path: path } : null;
  }

  match = /^machine:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match) return routeObject("infra", match[1]);

  match = /^infra:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match) return routeObject("infra", match[1]);

  // Operations owns deployed-unit identities; legacy Infra projections also
  // expose physical Hand instances. Both are Infra objects. This is distinct
  // from Runtime Center's `hand:<type>` selection key.
  match = /^deployed-unit:\/\/core\/([^/?#]+)\/?$/i.exec(value);
  if (match) return routeObject("infra", match[1]);

  match = /^hand:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match) return routeObject("infra", match[1]);

  match = /^team:\/\/(role|resource)\/([^/?#]+)\/?$/i.exec(value);
  if (match) {
    const id = semanticSegment(match[2]);
    return id ? {
      v: "map", kind: "team",
      obj: `${match[1].toLowerCase() === "role" ? "role" : "team-resource"}:${id}`,
    } : null;
  }

  match = /^omnigent-session:\/\/([^/?#]+)\/?$/i.exec(value);
  if (match && semanticSegment(match[1])) {
    return { v: "workbench", workbench: "execution", session: value.replace(/\/$/, "") };
  }

  match = /^project-intent:\/\/([^/?#]+)\/([^/?#]+)$/i.exec(value);
  if (match && semanticSegment(match[2])) {
    return routeObject("projects", match[1], { ptab: "intent", intent: value });
  }

  return null;
}

/**
 * External browser navigability. The complete dispatcher has three states:
 * Cockpit-owned semantic refs, external HTTP(S), and semantic identifiers
 * without a Cockpit reading surface. This predicate answers only the second.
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

/** The reference's kind, used to give a one-line explanation of what this
 string is and where it belongs. */
export function refScheme(href: string): string | null {
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(href);
  return m ? m[1].toLowerCase() : null;
}

const SCHEME_HINT: Record<string, string> = {
  kanban: "看板卡号 —— 粘进控制面或告诉手",
  repo: "仓库内路径 —— 粘进编辑器或告诉手",
  memory: "记忆条目 —— 粘给大脑",
  "project-memory": "项目记忆目录路径 —— 粘给大脑或手",
  desk: "Desk 文件路径 —— Cockpit 按当前身份读取",
  "deployed-unit": "基础设施部署对象 —— 交给 Operations 或手",
  hand: "基础设施 Hand 实例 —— 交给 Operations 或手",
  resource: "共享资源路径 —— 粘给大脑或手",
  "oc-app": "OC App 稳定引用 —— 粘给手调用",
  notebook: "笔记路径 —— Cockpit 只读；编辑仍在 Obsidian",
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
  internal: boolean;
  navigable: boolean;
  /** What a button or link should say. */
  verb: string;
  hint: string | null;
} {
  const internal = cockpitRouteForRef(ref.href) !== null;
  const navigable = isNavigable(ref.href);
  return {
    internal,
    navigable: internal || navigable,
    verb: internal ? "查看" : navigable ? "打开" : "复制引用",
    hint: internal || navigable ? null : refHint(ref.href),
  };
}
