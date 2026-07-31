import { useCallback, useMemo, useSyncExternalStore } from "react";
import { DOMAINS, NAV_KEYS, type DomainKey, type NavKey } from "./nav";

/**
 * URL 状态层 —— 把"我在看什么"从组件内存搬到地址栏。
 *
 * ## 为什么必须有
 * 原来全站只有一个 URL。后果不是"少了个功能",是四件每天都在发生的事都做不到:
 *   · 收藏不了("每周一早上先开团队体检"这种习惯无处安放);
 *   · 分享不了(跨机协作时没法把"看这条"发给另一台机上的自己);
 *   · 刷新即回首页(而面板 2 分钟轮询一次,刷新是常态动作);
 *   · **浏览器后退 = 退出整个应用** —— 这是最伤的一条:后退键在所有网页上的含义是
 *     "回到上一个视图",在这里却是"关掉座舱"。人会为此不敢点任何东西。
 *
 * ## 为什么不用 react-router
 * 装过,又卸了。理由有二,都不是偏好问题:
 *   1. **用不上**:router 的价值在嵌套路由 / loader / data API / 代码分割边界,
 *      这里一个都没用到 —— 我们要的只是"5 个视图 + 一把 query 参数"。
 *   2. **公网面板的攻击面**:实测 `npm audit`,7.11.0 挂 14 条公告、7.18.1(最新)仍挂 1 条
 *      (GHSA-qwww-vcr4-c8h2,RSC 模式 CSRF)。这台面板是**暴露在公网**的只读面,
 *      为一个用不到的能力长期背一条公告流不划算。卸掉后 `npm audit` = 0 vulnerabilities。
 *
 * ## 为什么是 query 参数而不是路径(/projects)
 * 路径式路由要求服务端把所有未知路径回退到 index.html(SPA fallback)。这个 web 包由
 * nginx / 静态服务托管,**面板服务里没有这条回退**,而改部署拓扑的代价远大于收益:
 * 一旦漏配,`/projects` 直接 404 —— 深链的意义正好被反噬。query 参数在任何静态服务器上
 * 都天然可用,同样可收藏、可分享、可前进后退。等哪天确认了 fallback 再换不迟。
 */

/** 视图键在 URL 里的参数名。短,因为它会出现在每一条被分享的链接里。 */
const VIEW_PARAM = "v";

const listeners = new Set<() => void>();

function emit(): void {
  for (const l of listeners) l();
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  // popstate 只在前进/后退时触发;pushState/replaceState 不触发,所以我们自己 emit
  window.addEventListener("popstate", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("popstate", cb);
  };
}

function readSearch(): string {
  return window.location.search;
}

/**
 * 写地址栏。
 *
 * `replace` 的判据是**这一步值不值得占一格后退历史**:
 *   · 切视图 / 开抽屉 → push(后退应该回到上一个视图、关掉抽屉);
 *   · 改筛选 / 改搜索词 → replace(否则打八个字要按八次后退才能退出去)。
 */
function write(next: URLSearchParams, replace: boolean): void {
  const qs = next.toString();
  const url = `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`;
  if (url === `${window.location.pathname}${window.location.search}${window.location.hash}`) return;
  if (replace) window.history.replaceState(null, "", url);
  else window.history.pushState(null, "", url);
  emit();
}

/** 当前 query 的只读快照。任何组件用它都会在 URL 变化时重渲染。 */
export function useSearchParams(): URLSearchParams {
  const search = useSyncExternalStore(subscribe, readSearch, () => "");
  return useMemo(() => new URLSearchParams(search), [search]);
}

export interface ParamOptions {
  /** 与默认值相同时把参数从 URL 里删掉 —— 地址栏里不该堆一串 `f=all&dim=category` 的废话。 */
  defaultValue?: string;
  replace?: boolean;
}

/**
 * 一个 query 参数 ↔ 一段 UI 状态。用法与 useState 同形,所以替换现有 useState 是逐行的。
 */
export function useParam(
  key: string,
  { defaultValue = "", replace = true }: ParamOptions = {},
): [string, (value: string) => void] {
  const params = useSearchParams();
  const value = params.get(key) ?? defaultValue;

  const set = useCallback(
    (next: string) => {
      const p = new URLSearchParams(window.location.search);
      if (!next || next === defaultValue) p.delete(key);
      else p.set(key, next);
      write(p, replace);
    },
    [key, defaultValue, replace],
  );

  return [value, set];
}

/**
 * 同一次交互里要改多个参数时用它(例:切透镜的同时清掉旧选中项)。
 * 分开调 `set` 会写两次历史,后退时出现"退一格只回滚了一半"的怪状态。
 */
export function useParamBatch(): (
  patch: Record<string, string | null>,
  opts?: { replace?: boolean },
) => void {
  return useCallback((patch, opts) => {
    const p = new URLSearchParams(window.location.search);
    for (const [k, v] of Object.entries(patch)) {
      if (v == null || v === "") p.delete(k);
      else p.set(k, v);
    }
    write(p, opts?.replace ?? true);
  }, []);
}

function isNavKey(v: string): v is NavKey {
  return (NAV_KEYS as readonly string[]).includes(v);
}

export function navigateToView(key: NavKey): void {
  const params = new URLSearchParams();
  if (key !== "home") params.set(VIEW_PARAM, key);
  write(params, false);
}

export function navigateWithParams(patch: Record<string, string | null>): void {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(patch)) {
    if (value != null && value !== "") params.set(key, value);
  }
  write(params, false);
}

export function patchCurrentParams(patch: Record<string, string | null>, replace = true): void {
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(patch)) {
    if (value == null || value === "") params.delete(key);
    else params.set(key, value);
  }
  write(params, replace);
}

/**
 * 当前视图 —— 切视图是 push(后退回上一个视图),并且**丢掉上一个视图的所有参数**:
 * `q=doctor` 是给基建表用的,带进团队门户只会让人看到一屏空表还不知道为什么。
 */
export function useView(): [NavKey, (key: NavKey) => void] {
  const params = useSearchParams();
  const raw = params.get(VIEW_PARAM) ?? "home";
  // One release of input compatibility for shared `?v=task&task=...` links.
  const normalized = raw === "task" ? "workitem" : raw;
  const view: NavKey = isNavKey(normalized) ? normalized : "home";

  const setView = useCallback((key: NavKey) => {
    navigateToView(key);
  }, []);

  return [view, setView];
}

/** 地图的四个上下文索引。写入时一次性换掉旧视图参数,不把旧筛选带进新索引。 */
export function useMapView(): [DomainKey, (key: DomainKey) => void] {
  const params = useSearchParams();
  const raw = params.get("kind") ?? "goals";
  const kind = DOMAINS.some((domain) => domain.key === raw) ? (raw as DomainKey) : "goals";

  const setMapView = useCallback((next: DomainKey) => {
    const p = new URLSearchParams();
    p.set(VIEW_PARAM, "map");
    p.set("kind", next);
    write(p, false);
  }, []);

  return [kind, setMapView];
}
