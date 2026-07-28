import type { RouteResult } from "../../../contract/interaction";
import { RefLink } from "./RefLink";

export function RouteCard({ route }: { route: RouteResult }) {
  return (
    <section className="oc-change-draft" aria-label="任务路由">
      <strong>需要规划后再落卡</strong>
      <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>{route.guide}</p>
      <RefLink refItem={route.destination} />
    </section>
  );
}