import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { NavigationBranch, NavigationNode } from "@/app/navigation/navigation.model";
import { navigateWorkspace } from "@/app/workspace/workspace-route";

export function registeredWorkspaceDestinations(branches: readonly NavigationBranch[]) {
  const destinations = new Map<string, { id: string; label: string; href: string }>();
  const visit = (nodes: readonly NavigationNode[], ancestors: readonly string[]) => {
    for (const node of nodes) {
      const path = [...ancestors, node.label];
      destinations.set(node.href, { id: node.id, label: path.join(" / "), href: node.href });
      visit(node.children ?? [], path);
    }
  };
  visit(branches, []);
  return [...destinations.values()];
}

export function WorkspaceCommandPalette({ branches, onClose }: {
  readonly branches: readonly NavigationBranch[];
  readonly onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const id = useId();
  const destinations = useMemo(() => registeredWorkspaceDestinations(branches), [branches]);
  const matches = destinations.filter((item) => `${item.label} ${item.id}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const activeIndex = Math.min(selected, Math.max(0, matches.length - 1));
  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const root = dialog.current;
    root?.showModal();
    input.current?.focus();
    return () => { root?.close(); previous?.focus({ preventScroll: true }); };
  }, []);
  useEffect(() => {
    dialog.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [activeIndex]);
  const jump = (href: string) => {
    onClose();
    navigateWorkspace(href, true);
  };
  return <dialog ref={dialog} className="oc-workspace-palette" data-desktop-palette aria-labelledby={`${id}-title`}
    onCancel={(event) => { event.preventDefault(); onClose(); }}
    onKeyDown={(event) => {
      if (event.key !== "Tab") return;
      const root = dialog.current;
      const focusable = root?.querySelectorAll<HTMLElement>('button:not([tabindex="-1"]), input');
      if (!focusable?.length) return;
      const first = focusable[0]!;
      const last = focusable[focusable.length - 1]!;
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="oc-workspace-palette__body">
      <header><h2 id={`${id}-title`}>前往工作面</h2><button type="button" onClick={onClose}>Esc<span className="oc-visually-hidden"> 关闭导航面板</span></button></header>
      <input ref={input} role="combobox" aria-label="查找产品导航" placeholder="输入页面名称…" value={query} aria-expanded="true"
        aria-controls={`${id}-results`} aria-autocomplete="list" aria-activedescendant={matches[activeIndex] ? `${id}-${matches[activeIndex].id}` : undefined}
        onChange={(event) => { setQuery(event.target.value); setSelected(0); }}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (matches.length) setSelected((activeIndex + (event.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length);
          } else if (event.key === "Enter" && matches[activeIndex]) {
            event.preventDefault(); jump(matches[activeIndex].href);
          }
        }} />
      <ul id={`${id}-results`} role="listbox" aria-label="可用工作面">
        {matches.map((item, index) => <li key={item.id} role="presentation">
          <button type="button" id={`${id}-${item.id}`} role="option" aria-selected={index === activeIndex} tabIndex={-1} onClick={() => jump(item.href)}>{item.label}<span aria-hidden="true">↵</span></button>
        </li>)}
      </ul>
      {!matches.length ? <p role="status">没有匹配的可用工作面。</p> : null}
      <footer>↑ ↓ 选择 · Enter 前往 · Esc 关闭</footer>
    </div>
  </dialog>;
}
