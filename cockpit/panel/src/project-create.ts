import type { CreateOptions } from "../../contract/experience.js";
import { PROJECT_CATEGORY_VALUES } from "../../contract/creation.js";
import { MAX_CONTENT, SLUG_RE, type Intent } from "../../contract/intent.js";
import { accept as acceptIntent } from "./intents.js";

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

const PROJECT_KEYS = new Set([
  "slug",
  "title",
  "content",
  "area",
  "goals",
  "category",
  "division",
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
  snapshot: Pick<CreateOptions, "projects" | "areas" | "goals" | "team">,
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
  const area = requiredString(source, "area", 64);
  const category = requiredString(source, "category", 40);
  if (!slug.ok) return slug;
  if (!title.ok) return title;
  if (!content.ok) return content;
  if (!area.ok) return area;
  if (!category.ok) return category;
  if (!SLUG_RE.test(slug.value)) return { ok: false, reason: "slug 非法" };
  if (
    !PROJECT_CATEGORY_VALUES.includes(
      category.value as (typeof PROJECT_CATEGORY_VALUES)[number],
    )
  ) {
    return { ok: false, reason: "category 不在受控值域" };
  }
  if (
    !snapshot.areas.some(
      (item) => item.status === "active" && item.slug === area.value,
    )
  ) {
    return { ok: false, reason: "area 不在当前 active authority 选项中" };
  }
  if (
    snapshot.projects.some((group) =>
      group.projects.some((item) => item.slug === slug.value),
    )
  ) {
    return {
      ok: false,
      reason: `项目 '${slug.value}' 已存在;新建入口不会覆盖已有声明`,
    };
  }

  const goals = source.goals ?? [];
  if (
    !Array.isArray(goals) ||
    goals.length > 64 ||
    goals.some((goal) => typeof goal !== "string" || !SLUG_RE.test(goal))
  ) {
    return { ok: false, reason: "goals 必须是最多 64 个合法 slug" };
  }
  const activeGoals = new Set(
    snapshot.goals
      .filter((goal) => goal.status === "active")
      .map((goal) => goal.slug),
  );
  if (goals.some((goal) => !activeGoals.has(goal)))
    return { ok: false, reason: "goals 含未知或非 active Goal" };

  let division: string | undefined;
  if (source.division != null && source.division !== "") {
    if (
      typeof source.division !== "string" ||
      source.division.length > 64 ||
      !snapshot.team.divisions.some((item) => item.key === source.division)
    ) {
      return { ok: false, reason: "division 不在当前 authority 选项中" };
    }
    division = source.division;
  }

  const accepted = acceptIntent({
    target: "project",
    slug: slug.value,
    title: title.value,
    content: content.value,
    area: area.value,
    category: category.value,
    goals,
    ...(division ? { division } : {}),
  });
  return accepted.ok
    ? { ok: true, value: accepted.intent }
    : { ok: false, reason: accepted.reason };
}
