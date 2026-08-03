/**
 * 记录杂思 / 上浮结论的公网侧受理 —— 设计见 `one-creator/docs/design/action-plane.md` §4.1。
 *
 * 公网写的是**提案**,私域 `notebook_capture` 的构造式校验才是权威。这里只做早失败,
 * 以及一件私域做不了的事:**把 principal 变成落点与署名**(私域看不到谁是 partner)。
 */

import {
  NOTE_KINDS,
  noteCaptureRejection,
  type NoteCaptureRequest,
  type NoteKind,
} from "../../../contract/notebook.js";
import type { Principal } from "../principal.js";

export interface AcceptedCapture {
  note_kind: NoteKind;
  body: string;
  title: string | null;
  source_ref: string | null;
  context: { view?: string; selection?: string } | null;
  /**
   * 私域落点前缀。**由 principal 决定,不接受请求体里的任何路径输入**
   * —— 连同"文件名一律服务端生成"一起,把路径穿越这一类从入口消灭。
   */
  inbox_scope: string;
  author: string;
}

function trimmed(value: unknown, max: number): string | null {
  if (typeof value !== "string") return null;
  const text = value.trim();
  if (!text) return null;
  return text.slice(0, max);
}

export function acceptCapture(
  body: unknown,
  principal: Principal,
): { ok: true; value: AcceptedCapture } | { ok: false; reason: string } {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return { ok: false, reason: "请求体必须是对象" };
  }
  const raw = body as Record<string, unknown>;

  const noteKind = raw.note_kind;
  if (typeof noteKind !== "string" || !NOTE_KINDS.includes(noteKind as NoteKind)) {
    return { ok: false, reason: `note_kind 必须是 ${NOTE_KINDS.join(" / ")}` };
  }

  const request: NoteCaptureRequest = {
    note_kind: noteKind as NoteKind,
    body: typeof raw.body === "string" ? raw.body : "",
    title: trimmed(raw.title, 200) ?? undefined,
    source_ref: trimmed(raw.source_ref, 256) ?? undefined,
  };
  const rejection = noteCaptureRejection(request);
  if (rejection) return { ok: false, reason: rejection };

  // partner 只能写 fleeting:deposit 是**上浮进长期记忆**的门,那是创始人的判断,
  // 不是协作者能替他做的(action-plane §7.2 写全开、但门本身仍是 founder 的)。
  if (principal.kind === "partner" && request.note_kind !== "fleeting") {
    return { ok: false, reason: "合作伙伴只能记录杂思" };
  }

  const context = raw.context;
  const parsedContext =
    context && typeof context === "object" && !Array.isArray(context)
      ? {
          view: trimmed((context as Record<string, unknown>).view, 40) ?? undefined,
          selection: trimmed((context as Record<string, unknown>).selection, 200) ?? undefined,
        }
      : null;

  // partner 落隔离目录并强制署名;founder 落 inbox 根。
  // 「写出去可以回收,读出去回不来」—— 写全开、读限 scope 的不对称是故意的。
  const safeId = principal.id.replace(/[^A-Za-z0-9._-]/g, "-").slice(0, 40) || "partner";
  const inbox_scope = principal.kind === "partner" ? `partner/${safeId}` : "";

  return {
    ok: true,
    value: {
      note_kind: request.note_kind,
      body: request.body.trim(),
      title: request.title ?? null,
      source_ref: request.source_ref ?? null,
      context: parsedContext,
      inbox_scope,
      author: principal.id,
    },
  };
}

/**
 * 私域工具调用。注意这里**没有** slug / path / filename —— 落盘文件名由私域从时间戳生成。
 * 公网多带的字段一律进不去(私域构造式白名单),这里不写只是不给错觉。
 */
export function captureToolCall(value: AcceptedCapture): {
  tool: string;
  args: Record<string, unknown>;
} {
  return {
    tool: "notebook_capture",
    args: {
      note_kind: value.note_kind,
      body: value.body,
      title: value.title,
      source_ref: value.source_ref,
      author: value.author,
      inbox_scope: value.inbox_scope,
      origin: "cockpit",
      context_view: value.context?.view ?? null,
      context_selection: value.context?.selection ?? null,
    },
  };
}
