/**
 * The page-filters closed set — the single source of truth.
 *
 * Why this lives in the contract layer rather than the web package: this
 * table used to live only in a frontend registry, while the apply-filter
 * action's input schema accepted two free-form length-capped strings. The
 * consequence: a model could generate any key/value pair, and it would pass
 * all the way through the panel and only get rejected in the browser —
 * burning a model call for nothing, with the failure surfacing as far from
 * its cause as possible.
 *
 * Moved into the contract, the panel can now offer legal keys to the model
 * as an enum when building its tool manifest: a filter outside the closed
 * set cannot even be proposed, the same idea as the manifest's other
 * constructive narrowing steps.
 *
 * Why the source of truth stays in the cockpit rather than the backend:
 * "which filters exist on the home page" describes what the screen looks
 * like, not who is asking — by this refactor's ownership criterion, that
 * belongs to the panel/web side. The backend should not need to know page
 * names. By contrast, the board actions closed set changes with what the
 * backend allows, so that one is a generated artifact instead.
 *
 * Two kinds of filter: enumerable (values is non-empty), which can be
 * handed to a model wholesale as an enum and is also used to enumerate
 * palette destinations; and open (pattern only), free-text search or a
 * slug, constrained only by shape. Both share pattern for final validation
 * — an enumerable filter's pattern is generated from its values, never
 * hand-written a second time.
 */

/** One filter's constraint. A non-empty values list means enumerable. */
export interface PageFilterSpec {
  /** Used for final validation. Auto-generated from values for an
  enumerable filter, avoiding the list and its regex drifting apart. */
  pattern: RegExp;
  /** The closed set; undefined for an open filter. */
  values?: readonly string[];
  /** One line describing what this filter narrows, fed into the apply-
  filter action's description to help a model choose correctly. */
  what: string;
}

function oneOf(values: readonly string[], what: string): PageFilterSpec {
  return { pattern: new RegExp(`^(${values.join("|")})$`), values, what };
}
function free(pattern: RegExp, what: string): PageFilterSpec {
  return { pattern, what };
}

const SLUG = /^[a-z0-9][a-z0-9._-]{0,63}$/;
const LABEL = /^[A-Za-z0-9㐀-鿿][A-Za-z0-9._\-㐀-鿿 ]{0,79}$/;
const QUERY = /^.{0,80}$/;

export const PAGE_FILTERS: Record<string, Record<string, PageFilterSpec>> = {
  home: {
    act: oneOf(["all", "decide", "know", "noise"], "可行动性分诊:要不要我动"),
    f: oneOf(["all", "decision", "digest", "workflow", "infra", "cost"], "来源频道"),
    mode: oneOf(["list", "queue"], "甲板形态:列表总览 / 逐条决策队列"),
  },
  runs: {
    st: oneOf(["blocked", "working", "queued", "done", "ended", "unknown"], "卡状态"),
    hold: oneOf(["human", "system"], "卡在谁那儿"),
    // resolution switch: the WorkItem list (business layer) versus the card
    // board (execution layer) — two resolutions of the same work, not two
    // pages. The board deliberately stays at the card layer, never rolled
    // up into WorkItem
    bv: oneOf(["list", "board"], "分辨率:WorkItem 列表 / Card 看板"),
    // the receipt history drawer, formerly its own channel, plus its project filter
    hist: oneOf(["1"], "展开回执历史抽屉"),
    // a sentinel value marks the "no project" bucket, so this cannot use
    // the plain slug pattern alone
    proj: free(/^(~none|[a-z0-9][a-z0-9-]{0,63})$/, "按项目筛回执(~none = 无项目)"),
  },
  projects: {
    dim: oneOf(["area", "category", "division", "substrate", "exposure"], "分组维度"),
    group: free(LABEL, "只看某个分组"),
    q: free(QUERY, "关键词搜索"),
  },
  team: {
    lens: oneOf(["roster", "catalog", "matrix", "health"], "团队视角"),
    division: free(SLUG, "只看某个 division"),
    q: free(QUERY, "关键词搜索"),
  },
  infra: {
    axis: oneOf(["bucket", "layer", "gap"], "基建分轴"),
    bucket: free(LABEL, "只看某个 bucket"),
    q: free(QUERY, "关键词搜索"),
  },
  goals: {
    area: free(SLUG, "只看某个领域下的目标"),
  },
};

/** The union of every filter key used across all pages, offered as the
 enum for the apply-filter action's key. */
export const PAGE_FILTER_KEYS: readonly string[] = [
  ...new Set(Object.values(PAGE_FILTERS).flatMap((byKey) => Object.keys(byKey))),
].sort();

/** A human-readable summary for the model: which page has which filters
 and what each narrows, fed into the input schema's description. */
export function describePageFilters(): string {
  const head = "在当前页面的受控筛选闭集中更新视图状态。各页可用筛选与取值:";
  const lines = Object.entries(PAGE_FILTERS).map(([view, byKey]) => {
    const parts = Object.entries(byKey).map(([key, spec]) =>
      spec.values ? `${key}=${spec.values.join("|")}` : `${key}=<${spec.what}>`,
    );
    return `${view}: ${parts.join(" · ")}`;
  });
  return [head, ...lines].join(String.fromCharCode(10));
}

/** Every (view, key, value) triple across enumerable filters, used to
 enumerate command-palette destinations. */
export function enumerablePageFilters(): Array<{ view: string; key: string; value: string; what: string }> {
  const out: Array<{ view: string; key: string; value: string; what: string }> = [];
  for (const [view, byKey] of Object.entries(PAGE_FILTERS)) {
    for (const [key, spec] of Object.entries(byKey)) {
      for (const value of spec.values ?? []) out.push({ view, key, value, what: spec.what });
    }
  }
  return out;
}
