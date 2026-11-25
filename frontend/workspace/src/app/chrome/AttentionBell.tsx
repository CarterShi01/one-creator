import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AttentionMark } from "@/ui";
import { NavigationIcon } from "@/ui/enterprise";
import { Popover } from "@/ui/primitives";
import { hubQueries, messageHref, messageTarget, useAfterFirstPaint } from "@/query";
import "./attention-bell.css";

const ALL_HREF = "/cockpit?v=automation&automation_view=messages";

/**
 * What waits for the person, reachable from every page. Each row goes straight
 * to where the matter is settled (the task, the project), not to a message
 * list. With nothing waiting it is only a quiet icon.
 */
export function AttentionBell({ onNavigate }: { readonly onNavigate: (href: string) => void }) {
  const [open, setOpen] = useState(false);
  // The bell follows the page: on a first open the page's own read goes first.
  const ready = useAfterFirstPaint();
  const attention = useQuery({ ...hubQueries.attention(), enabled: ready || open });
  const waiting = attention.data?.waiting ?? 0;
  const items = attention.data?.items ?? [];
  const go = (href: string) => { setOpen(false); onNavigate(href); };
  const label = waiting ? `${waiting} 件事等你处理` : "没有事等你处理";
  return <Popover open={open} onOpenChange={setOpen} label="等你处理的事" className="oc-attention-panel"
    anchor={<button type="button" className="oc-attention-bell" aria-label={label} title={label} aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
      <NavigationIcon name="bell" /><AttentionMark waiting={waiting} />
    </button>}>
    <header>{waiting ? `${waiting} 件事等你` : "现在没有事等你"}</header>
    {items.length ? <ul>{items.map((item) => {
      const href = messageTarget(item.message)?.href ?? messageHref(item.message.message_id);
      return <li key={item.message.message_id}><a href={href} onClick={(event) => { event.preventDefault(); go(href); }}>
        <small>{item.type.name}</small><strong>{item.message.summary}</strong>
      </a></li>;
    })}</ul> : <p>Agent 需要你决定或回答时，会出现在这里。</p>}
    <footer><a href={ALL_HREF} onClick={(event) => { event.preventDefault(); go(ALL_HREF); }}>查看全部消息 →</a></footer>
  </Popover>;
}
