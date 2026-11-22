import { useEffect, useId, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { beginOperation } from "../../platform/diagnostics";
import { searchCommandContent } from "../../query/command-search";
import { commandDetail, executeCommand, useCommands } from "../commands";
import { closeCommandPalette, commandPaletteOpen, restoreCommandPaletteFocus } from "../workspace/commands";
import { navigateWorkspace } from "../workspace/workspace-route";
import { useRecentDestinations } from "../workspace/history";
import { Dialog } from "../../ui/primitives";
import "./command-palette.css";

export function WorkspaceCommandPalette() {
  const dialog = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(""), [debounced, setDebounced] = useState("");
  const [selected, setSelected] = useState(0);
  const commands = useCommands(), id = useId();
  const recent = useRecentDestinations();
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);
  const search = useQuery({
    queryKey: ["command-search", debounced], queryFn: ({ signal }) => searchCommandContent(debounced, signal),
    enabled: debounced.length >= 2 && debounced.length <= 200, staleTime: 30_000, retry: false,
  });
  const text = query.trim().toLocaleLowerCase();
  const matches = [
    ...(!text ? recent.slice(0, 5).map((result) => ({
      id: `recent:${result.href}`, label: result.label, detail: "最近访问",
      run: () => { beginOperation({ event: "command", control: "keyboard", name: "前往" }); navigateWorkspace(result.href, true); },
    })) : []),
    ...commands.filter((command) => command.id !== "app.palette" && command.enabled && `${command.label} ${command.id}`.toLocaleLowerCase().includes(text))
      .map((command) => ({ id: command.id, label: command.label, detail: command.shortcut ?? commandDetail(command.id) ?? "命令",
        run: () => { void executeCommand(command.id); } })),
    ...(debounced === query.trim() ? search.data?.matches ?? [] : []).map((result) => ({
      ...result, run: () => { beginOperation({ event: "command", control: "keyboard", name: "前往" }); navigateWorkspace(result.href, true); },
    })),
  ];
  const active = Math.min(selected, Math.max(0, matches.length - 1));
  useEffect(() => {
    dialog.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [active]);
  const choose = (index: number) => {
    const result = matches[index];
    if (!result) return;
    closeCommandPalette(false);
    result.run();
  };
  return <Dialog ref={dialog} open title="前往工作面" initialFocus={input}
    onOpenChange={(open) => { if (!open) closeCommandPalette(); }} onCloseAutoFocus={(event) => { event.preventDefault(); restoreCommandPaletteFocus(); }}
    className="oc-workspace-palette" data-desktop-palette aria-labelledby={`${id}-title`}>
    <div className="oc-workspace-palette__body">
      <header><h2 id={`${id}-title`}>前往工作面</h2><button type="button" onClick={() => closeCommandPalette()}>Esc<span className="oc-visually-hidden"> 关闭命令面板</span></button></header>
      <input ref={input} role="combobox" aria-label="查找命令与内容" placeholder="查找命令、项目、工作或资料…" maxLength={200}
        value={query} aria-expanded={commandPaletteOpen()} aria-controls={`${id}-results`} aria-autocomplete="list"
        aria-activedescendant={matches[active] ? `${id}-result-${active}` : undefined}
        onChange={(event) => { setQuery(event.target.value); setSelected(0); }}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (matches.length) setSelected((active + (event.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length);
          } else if (event.key === "Enter") { event.preventDefault(); choose(active); }
        }} />
      <ul id={`${id}-results`} role="listbox" aria-label="命令与内容">
        {matches.map((result, index) => <li key={result.id} role="presentation">
          <button type="button" id={`${id}-result-${index}`} role="option" aria-selected={index === active} tabIndex={-1}
            onClick={() => choose(index)}>{result.label}<span>{result.detail}</span></button>
        </li>)}
      </ul>
      {debounced.length >= 2 && search.isFetching ? <p role="status">正在查找内容…</p> : null}
      {debounced.length >= 2 && search.isError ? <p role="alert">内容暂时无法查找，请检查连接。</p> : null}
      {search.data?.unavailable.length ? <p role="status">{search.data.unavailable.join("、")}暂时无法查找。</p> : null}
      {!matches.length && !search.isFetching ? <p role="status">没有匹配的可用命令或内容。</p> : null}
      <footer>↑ ↓ 选择 · Enter 执行 · Esc 关闭</footer>
    </div>
  </Dialog>;
}
