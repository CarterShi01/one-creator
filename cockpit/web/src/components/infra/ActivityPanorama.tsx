import { EmptyState } from "../States";
import type { ActivityPanoramaSource, ActivitySeatSource } from "../../types";

/**
 * 实测面 —— 与本页上半部分的声明面成对:上面是「我有哪些机器和席位」,
 * 这里是「它们此刻真的在跑吗、在做什么」。
 *
 * 三条渲染纪律,每一条都对应一种会骗人的画法:
 *
 * 1. **陈旧不画成「离线」。** 三态里 `stale` 的意思是「说不准」。画成红色的
 *    「离线」会让人去重启一台其实好好的机器;画成绿色更糟。所以它自己一格,
 *    用「说不准」这四个字。
 * 2. **声明了却从没上报过的席位照样占一行。** 那正是最该被看见的一行 ——
 *    只列上报过的,会恰好把「装完就没动静」的那台藏起来。
 * 3. **源不可达 ≠ 没有席位。** `activity == null` 渲染成源故障,不是空态。
 *    把「看不见」画成「看见了没有」是这块数据唯一不可原谅的错。
 *
 * 不新增左栏入口:它回答的是同一个问题的另一半(期望 ↔ 实测),而域徽章只表达
 * 「有几件事需要你」——观测本身从不构成待办。
 */

const FRESHNESS: Record<ActivitySeatSource["freshness"], { label: string; color: string }> = {
  fresh: { label: "在", color: "var(--ok)" },
  stale: { label: "说不准", color: "var(--warn)" },
  unknown: { label: "没上报过", color: "var(--muted)" },
};

const KIND_LABEL: Record<string, string> = {
  automatic: "自动",
  interactive: "人在开",
};

function age(seconds: number | null): string {
  if (seconds == null) return "—";
  if (seconds < 90) return "刚刚";
  if (seconds < 3600) return `${Math.round(seconds / 60)} 分钟前`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)} 小时前`;
  return `${Math.round(seconds / 86400)} 天前`;
}

function seatName(seat: ActivitySeatSource): string {
  if (seat.title) return seat.title;
  if (seat.hand_ref) return seat.hand_ref.replace(/^hand:\/\//, "");
  return seat.node_id ?? "(未命名席位)";
}

function doingText(seat: ActivitySeatSource): string {
  if (seat.doing.length > 0) {
    const job = seat.doing[0];
    const where = job.project ? `${job.project} · ` : "";
    const extra = seat.doing.length > 1 ? ` +${seat.doing.length - 1}` : "";
    return `${where}${job.card_ref?.split("/").pop() ?? "一张卡"}${extra}`;
  }
  // 交互席位报的是「我在哪个项目」,自动席位报的是「我被允许领哪些项目」——
  // 两者刻意不同名也不同义,这里也不合并成一句。
  if (seat.kind === "interactive" && seat.project) return `${seat.project}(会话中)`;
  if (seat.known && seat.kind === "automatic") return "空闲";
  return "—";
}

export function ActivityPanorama({ activity }: { activity: ActivityPanoramaSource | null }) {
  if (activity == null) {
    return (
      <section className="grid gap-2">
        <span className="oc-eyebrow">实测</span>
        <EmptyState
          tone="bad"
          title="读不到观测面"
          hint="这不表示没有席位在跑,而是这次没查到。修好之前不要据此下结论。"
        />
      </section>
    );
  }

  const seats = activity.seats;
  if (seats.length === 0) {
    return (
      <section className="grid gap-2">
        <span className="oc-eyebrow">实测</span>
        <EmptyState
          title="还没有任何席位上报过"
          hint="在一台装了手的机器上跑 oc activity install,它就会出现在这里"
        />
      </section>
    );
  }

  const known = seats.filter((seat) => seat.known);
  const busy = known.filter((seat) => seat.doing.length > 0 || seat.active > 0);

  return (
    <section className="grid gap-2">
      <div className="flex items-baseline gap-3">
        <span className="oc-eyebrow">实测</span>
        <span className="text-xs" style={{ color: "var(--muted)" }}>
          {known.length} 个席位有动静 · {busy.length} 个在干活 ·{" "}
          {activity.unknown_seats} 个说不准
        </span>
      </div>
      <table className="oc-table oc-table-fixed">
        <thead>
          <tr>
            <th className="w-[210px]">席位</th>
            <th className="w-[110px]">机器</th>
            <th className="w-[90px]">类型</th>
            <th className="w-[100px]">在场</th>
            <th>在做什么</th>
            <th className="w-[110px]">最后一次</th>
          </tr>
        </thead>
        <tbody>
          {seats.map((seat, index) => {
            const tone = FRESHNESS[seat.freshness] ?? FRESHNESS.unknown;
            return (
              <tr key={`${seat.hand_ref ?? ""}:${seat.node_id ?? index}`}>
                <td style={{ color: "var(--ink)" }}>
                  {seatName(seat)}
                  {seat.undeclared ? (
                    <span className="text-xs" style={{ color: "var(--warn)" }}>
                      {" "}
                      · 未声明
                    </span>
                  ) : null}
                </td>
                <td className="mono text-xs" style={{ color: "var(--muted)" }}>
                  {seat.machine_ref?.replace(/^machine:\/\//, "") ?? "—"}
                </td>
                <td className="text-xs" style={{ color: "var(--muted)" }}>
                  {seat.kind ? KIND_LABEL[seat.kind] ?? seat.kind : "—"}
                </td>
                <td className="text-xs" style={{ color: tone.color }}>
                  {tone.label}
                  {seat.health !== "ok" && seat.known ? ` · ${seat.health}` : ""}
                </td>
                <td className="text-xs" style={{ color: "var(--muted)" }}>
                  {doingText(seat)}
                </td>
                <td className="mono text-xs" style={{ color: "var(--muted)" }}>
                  {age(seat.age_seconds)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
