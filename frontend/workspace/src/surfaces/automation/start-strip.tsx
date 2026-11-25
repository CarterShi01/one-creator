import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { agentQueries, hubQueries } from "@/query";

const DISMISSED = "oc.automation.start-strip.dismissed";

export const ROUTER_HREF = "/cockpit?v=automation";

export function schedulesHref(params: Readonly<Record<string, string>> = {}): string {
  return `/cockpit?${new URLSearchParams({ v: "automation", automation_view: "schedules", ...params })}`;
}

function readDismissed(): boolean {
  try { return window.localStorage.getItem(DISMISSED) === "1"; } catch { return false; }
}

/**
 * 起步条 (5.2): under the four tabs while the three parts are not all set up,
 * in the order they depend on each other — someone to do the work, someone to
 * keep watch, then times. Only the first, while missing, is emphasised.
 */
export function StartStrip({ onNavigate, runningHref }: { readonly onNavigate: (href: string) => void; readonly runningHref: string }) {
  const dispatch = useQuery(agentQueries.dispatch());
  const overview = useQuery(hubQueries.overview());
  const schedules = useQuery(hubQueries.schedules());
  const [dismissed, setDismissed] = useState(readDismissed);
  if (dismissed || !dispatch.data || !overview.data || !schedules.data) return null;
  const hosting = (dispatch.data.machines ?? []).filter((machine) => machine.online).length;
  const router = overview.data.seat;
  const scheduled = schedules.data.schedules.length;
  if (hosting && router && scheduled) return null;
  const items = [
    { id: "hosting", done: hosting > 0, href: runningHref,
      text: hosting ? `${hosting} 台电脑在托管` : "让一台电脑能干活" },
    { id: "router", done: Boolean(router), href: ROUTER_HREF,
      text: router ? `${router.label} 是你的中控` : "设一个中控（可选）" },
    { id: "schedule", done: scheduled > 0, href: scheduled ? schedulesHref() : schedulesHref({ act: "new" }),
      text: scheduled ? `${scheduled} 条定时` : "建第一条定时（可选）" },
  ];
  const dismiss = () => {
    try { window.localStorage.setItem(DISMISSED, "1"); } catch { /* only this session then */ }
    setDismissed(true);
  };
  return <nav className="oc-hub-start" aria-label="自动化起步">
    <ol>{items.map((item) => <li key={item.id} data-done={item.done || undefined}
      data-emphasis={item.id === "hosting" && !item.done ? "true" : undefined}>
      <a href={item.href} onClick={(event) => { event.preventDefault(); onNavigate(item.href); }}>
        <i aria-hidden="true" />{item.text}{item.done ? null : " →"}</a>
    </li>)}</ol>
    <button type="button" data-variant="quiet" aria-label="收起起步条" onClick={dismiss}>收起</button>
  </nav>;
}
