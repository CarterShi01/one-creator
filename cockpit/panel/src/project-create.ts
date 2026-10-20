import type { CreateOptions } from "../../contract/experience.js";
import { MAX_CONTENT, SLUG_RE, type Intent } from "../../contract/intent.js";
import { accept as acceptIntent } from "./intents.js";

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

const PROJECT_KEYS = new Set([
  "slug",
  "title",
  "content",
  "parent",
  "tags",
]);

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? (raw as Record<string, unknown>)
    : null;
}

function requiredString(
  source: Record<string, unknown>,
  field: string,
  maxLength: number,
): Accepted<string> {
  if (typeof source[field] !== "string")
    return { ok: false, reason: `${field} 必须是字符串` };
  const value = source[field].trim();
  return value && value.length <= maxLength
    ? { ok: true, value }
    : { ok: false, reason: `${field} 长度须为 1-${maxLength}` };
}

export function acceptProjectCreate(
  catalog: Pick<CreateOptions, "projects">,
  raw: unknown,
): Accepted<Intent> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "Project create 必须是对象" };
  const extra = Object.keys(source).filter((key) => !PROJECT_KEYS.has(key));
  if (extra.length)
    return {
      ok: false,
      reason: `Project create 含未知字段:${extra.join(",")}`,
    };

  const slug = requiredString(source, "slug", 64);
  const title = requiredString(source, "title", 80);
  const content = requiredString(source, "content", MAX_CONTENT);
  if (!slug.ok) return slug;
  if (!title.ok) return title;
  if (!content.ok) return content;
  if (!SLUG_RE.test(slug.value)) return { ok: false, reason: "slug 非法" };
  if (
    catalog.projects.some((group) =>
      group.projects.some((item) => item.slug === slug.value),
    )
  ) {
    return {
      ok: false,
      reason: `项目 '${slug.value}' 已存在;新建入口不会覆盖已有声明`,
    };
  }

  const tags = source.tags ?? [];
  if (
    !Array.isArray(tags) || tags.length > 64 ||
    tags.some((tag) => typeof tag !== "string" || !/^[a-z0-9][a-z0-9._-]*(?::[a-z0-9][a-z0-9._-]*)?$/.test(tag)) ||
    new Set(tags).size !== tags.length
  ) {
    return { ok: false, reason: "tags 必须是最多 64 个不重复的合法标签" };
  }
  const parent = source.parent == null || source.parent === "" ? null : String(source.parent);
  if (parent !== null && (!SLUG_RE.test(parent) || !catalog.projects.some((group) =>
    group.projects.some((item) => item.slug === parent && item.status !== "archived")))) {
    return { ok: false, reason: "parent 必须是当前可见且未归档的 Project" };
  }

  const accepted = acceptIntent({
    target: "project",
    slug: slug.value,
    title: title.value,
    content: content.value,
    parent,
    tags: [...tags].sort(),
  });
  return accepted.ok
    ? { ok: true, value: accepted.intent }
    : { ok: false, reason: accepted.reason };
}
