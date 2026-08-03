/**
 * 页面筛选闭集(Page Filters)—— **唯一真相源**。
 *
 * ## 为什么在契约层而不在 web
 *
 * 此前这张表只活在 `web/src/actions/registry.ts::FILTERS`,而 `ui.apply-filter` 的
 * `inputSchema` 是两个自由 `maxLength` 串。后果:**模型可以生成任意 key/value,
 * 一路穿过 panel,到浏览器才被拒** —— 白烧一轮模型调用,而且失败发生在离原因最远的地方。
 *
 * 收进契约后,panel 编 manifest 时就能把合法 key 作为 `enum` 交给模型:
 * 不在闭集里的筛选**连提都提不出来**,与 `manifest.ts` 那三道构造式收窄同一条思路。
 *
 * ## 为什么真相源留在 cockpit 而不是 brain
 *
 * 「home 页有哪些筛选」是**屏幕长什么样**,不是「谁在问」——按本轮重构的归属判据,
 * 它归 panel/web 这一侧。brain 不该知道页面叫什么名字。
 * (对比:`BOARD_ACTIONS` 随 brain 放行面变,所以那份是生成物。)
 *
 * ## 两类筛选
 *
 * · **枚举型**(`values` 非空)—— 可以整份交给模型当 `enum`,也用于 palette 穷举目的地;
 * · **开放型**(只有 `pattern`)—— 自由文本搜索 / slug,只能给形状约束。
 *   两者共用 `pattern` 做最终校验,枚举型的 pattern 由 `values` 生成,**不手写第二遍**。
 */

/** 一条筛选的约束。`values` 有值 = 枚举型。 */
export interface PageFilterSpec {
  /** 最终校验用。枚举型由 `values` 自动生成,避免"列表改了正则没改"。 */
  pattern: RegExp;
  /** 闭集;开放型为 undefined。 */
  values?: readonly string[];
  /** 一句话:这个筛选在筛什么。进 `ui.apply-filter` 的 description,帮模型选对。 */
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
    // 分辨率切换:WorkItem 列表(业务层) ↔ Card 看板(执行层)。同一批活的两个分辨率,
    // 不是两个页面 —— 看板刻意留在 Card 层,不上卷到 WorkItem(ADR 0083 §6 / 0087)。
    bv: oneOf(["list", "board"], "分辨率:WorkItem 列表 / Card 看板"),
    // 回执历史抽屉(原「记录」频道)+ 它的项目筛选。
    hist: oneOf(["1"], "展开回执历史抽屉"),
    // `~none` 是「无项目」桶的哨兵,故不能只用 SLUG。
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

/** 所有页面用到的筛选键的并集 —— 给 `ui.apply-filter` 的 `key` 当 enum。 */
export const PAGE_FILTER_KEYS: readonly string[] = [
  ...new Set(Object.values(PAGE_FILTERS).flatMap((byKey) => Object.keys(byKey))),
].sort();

/** 给模型看的一段人话:哪个页面有哪些筛选、各自筛什么。进 inputSchema 的 description。 */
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

/** 枚举型筛选的全部 (view,key,value) 三元组 —— ⌘P palette 穷举目的地用(S4.3)。 */
export function enumerablePageFilters(): Array<{ view: string; key: string; value: string; what: string }> {
  const out: Array<{ view: string; key: string; value: string; what: string }> = [];
  for (const [view, byKey] of Object.entries(PAGE_FILTERS)) {
    for (const [key, spec] of Object.entries(byKey)) {
      for (const value of spec.values ?? []) out.push({ view, key, value, what: spec.what });
    }
  }
  return out;
}
