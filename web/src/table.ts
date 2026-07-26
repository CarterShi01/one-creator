import { useCallback, useMemo } from "react";
import { useParam } from "./url";

/**
 * 表格排序 —— 控制台里的表**不能只有一种顺序**。
 *
 * 原来三张表(花名册 / 目录 / 能力原子)都是写死的排序:花名册按部门再按装备数、
 * 目录按被用次数、基建按桶序。这些默认值都合理,但"合理的默认"不等于"唯一的顺序":
 * 治理时想按名字找一个、排查时想把 red 顶上来、盘点时想按最少复用排 —— 一个都做不到。
 *
 * 排序键写进 URL(`?sort=name:asc`),所以"按孤儿排的目录"这种视图可以被收藏、被发出去。
 */
export type SortDir = "asc" | "desc";

export interface SortState {
  key: string | null;
  dir: SortDir;
}

/** 一列的取值器。返回 string 用本地化比较(中文按拼音),number 直接比。 */
export type SortAccessors<T> = Record<string, (row: T) => string | number | boolean>;

function compare(a: string | number | boolean, b: string | number | boolean): number {
  if (typeof a === "string" && typeof b === "string") return a.localeCompare(b, "zh-CN");
  return Number(a) - Number(b);
}

export function useSort<T>(
  rows: T[],
  accessors: SortAccessors<T>,
  /** URL 参数名。同一页有两张表时必须给不同的名字,否则互相踩。 */
  paramKey = "sort",
): {
  sorted: T[];
  state: SortState;
  toggle: (key: string) => void;
} {
  const [raw, setRaw] = useParam(paramKey);

  const state = useMemo<SortState>(() => {
    const [key, dir] = raw.split(":");
    if (!key || !(key in accessors)) return { key: null, dir: "asc" };
    return { key, dir: dir === "desc" ? "desc" : "asc" };
  }, [raw, accessors]);

  const sorted = useMemo(() => {
    if (!state.key) return rows;
    const get = accessors[state.key];
    const sign = state.dir === "asc" ? 1 : -1;
    // 复制再排:直接排会就地改掉调用方的数组(上游可能是 memo 过的快照切片)
    return [...rows].sort((a, b) => sign * compare(get(a), get(b)));
  }, [rows, accessors, state]);

  const toggle = useCallback(
    (key: string) => {
      // 三态循环:升 → 降 → **回到默认顺序**。没有第三态的话,人一旦点了就再也回不去
      // 后端预排的那个顺序 —— 而那个顺序往往才是最有信息量的(比如 severity desc)。
      if (state.key !== key) setRaw(`${key}:asc`);
      else if (state.dir === "asc") setRaw(`${key}:desc`);
      else setRaw("");
    },
    [state, setRaw],
  );

  return { sorted, state, toggle };
}
