import { useEffect, useMemo } from "react";
import type { CockpitSnapshot } from "./types";

/**
 * 时间维度 —— 座舱里唯一的"变化"。
 *
 * ## 为什么必须有
 * 在这之前所有视图都是**此刻快照**:几条硬门、几个红、几个孤儿。没有一处能回答
 * "这是在变好还是变坏"。而创始人真正要决定的事几乎都是趋势问题 ——
 * "阻塞是不是在堆积""红的是不是同一个在反复红"。
 * **没有变化的座舱只是一张体检单**,体检单看一次就够,座舱要每天看。
 *
 * ## 为什么可以在前端做,又不破"无第二真相源"
 * 存的不是真相,是**这台机对投影的观测记录** —— 与 triage.ts 同一性质,自限也照抄:
 *   1. 只存少量标量(每个时间点五个数)与时间戳,**不存任何消息正文、名称、路径**;
 *   2. 只落 localStorage,不写 bus、不回私域;
 *   3. 以 `generated_at` 去重:同一份快照被轮询多次只记一次 ——
 *      否则"每 2 分钟一个点"会把一条静止的线画成密集锯齿。
 *
 * 所以它回答的是"**我这台机看到的**过去两天",不是"系统的历史"。
 * UI 上必须这么写,不能让它冒充服务端指标。真要全局历史,那是 dumper 的活。
 */
const KEY = "oc-cockpit:trend:v1";

/** 48 个点。按 dumper 10 分钟一推算 ≈ 8 小时;按每天开几次算能覆盖一两周。 */
const MAX_POINTS = 48;

export interface TrendPoint {
  /** 快照的 generated_at(毫秒)。去重键。 */
  t: number;
  /** 需要你处理的项目数 */
  projects: number;
  /** 团队待收拾 */
  team: number;
  /** 基建异常 */
  infra: number;
  /** 甲板上的消息条数 */
  messages: number;
  /** 失联源数 */
  dead: number;
}

export type TrendKey = Exclude<keyof TrendPoint, "t">;

function read(): TrendPoint[] {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return Array.isArray(parsed) ? (parsed as TrendPoint[]) : [];
  } catch {
    return [];
  }
}

function write(points: TrendPoint[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(points));
  } catch {
    /* 存储满/被禁:趋势是增益,不是依赖 */
  }
}

function measure(s: CockpitSnapshot): TrendPoint {
  return {
    t: Date.parse(s.generated_at) || Date.now(),
    projects: s.projects.flatMap((g) => g.projects).filter((p) => p.attention).length,
    team: s.team.portal?.health.length ?? 0,
    infra: s.infra.flatMap((g) => g.items).filter((i) => i.health === "red" || (i.critical && !i.presence))
      .length,
    messages: s.messages.length,
    dead: Object.values(s.sources).filter((x) => !x.ok).length,
  };
}

/**
 * 记录当前快照并返回全部历史。
 * 调用点必须唯一(Shell),否则同一份快照会被写多次 —— 虽然去重挡得住,但白跑。
 */
export function useTrend(snapshot: CockpitSnapshot | null): TrendPoint[] {
  const point = useMemo(() => (snapshot ? measure(snapshot) : null), [snapshot]);

  useEffect(() => {
    if (!point) return;
    const prev = read();
    if (prev.length > 0 && prev[prev.length - 1].t === point.t) return; // 同一份快照,不重复记
    write([...prev, point].slice(-MAX_POINTS));
  }, [point]);

  // 读一次即可:这个数组只在快照变化时变,而快照变化必然引起重渲染
  return useMemo(() => (point ? read() : []), [point]);
}

/** 与上一个观测点的差。null = 只有一个点,还谈不上趋势。 */
export function delta(points: TrendPoint[], key: TrendKey): number | null {
  if (points.length < 2) return null;
  return points[points.length - 1][key] - points[points.length - 2][key];
}
