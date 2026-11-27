import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { spaceQueries } from "@/query/space.queries";
import { useConnectionState } from "@/query/connection-state";

export function MobileProjectContext({ project, initiallyOpen = false, initialPath = "", initialRef = "" }: {
  readonly project: string; readonly initiallyOpen?: boolean; readonly initialPath?: string; readonly initialRef?: string;
}) {
  const prefix = `project://${project}/context/`;
  const [open, setOpen] = useState(initiallyOpen), [path, setPath] = useState(initialPath),
    [selected, setSelected] = useState(initialRef.startsWith(prefix) ? initialRef : "");
  const [error, setError] = useState("");
  const connection = useConnectionState();
  const identity = useQuery({ ...spaceQueries.resource("project", project, "identity"), enabled: open });
  const directory = useQuery({ ...spaceQueries.resources(project, path), enabled: open });
  const body = useQuery({ ...spaceQueries.resourceBody(project, selected), enabled: open && !!selected });
  const card = identity.data?.projects.flatMap((group) => group.projects).find((value) => value.slug === project);
  return <details open={open} onToggle={(event) => setOpen(event.currentTarget.open)} className="oc-mobile-next__project">
    <summary>查看项目信息与资料</summary>
    {identity.isPending ? <p role="status">正在读取项目信息…</p> : identity.isError && !identity.data ? <p role="alert">项目信息暂时无法读取。<button onClick={() => void identity.refetch()}>重新读取</button></p>
      : card ? <><h3>{card.title}</h3><p>{card.description || "没有补充说明。"}</p></> : <p>没有读取到当前项目的说明。</p>}
    {path ? <button type="button" onClick={() => { setSelected(""); setPath(path.split("/").slice(0, -1).join("/")); }}>← 返回上一级资料</button> : null}
    {directory.isPending ? <p role="status">{connection.network === "offline" ? "这份目录未在当前设备读取过，请联网后重试。" : "正在读取资料目录…"}</p>
      : directory.isError && !directory.data ? <p role="alert">资料目录暂时无法读取。<button onClick={() => void directory.refetch()}>重新读取</button></p>
        : <ul>{directory.data?.entries.filter((entry) => path || ["notes", "resources"].includes(entry.name)).map((entry) => <li key={entry.ref}>
          <button type="button" aria-current={selected === entry.ref || undefined} onClick={() => {
            if (!entry.ref.startsWith(prefix)) { setError("资料引用不属于当前项目，请重新读取。"); return; }
            setError("");
            if (entry.kind === "file") setSelected(entry.ref);
            else { setSelected(""); setPath(entry.ref.slice(prefix.length)); }
          }}>{entry.name}{entry.kind === "file" ? "" : " /"}</button>
        </li>)}</ul>}
    {selected ? <section aria-label="项目资料正文">
      {body.isPending ? <p role="status">{connection.network === "offline" ? "这份正文未在当前设备读取过。" : "正在读取正文…"}</p>
        : body.isError && !body.data ? <p role="alert">资料正文暂时无法读取。<button onClick={() => void body.refetch()}>重新读取</button></p>
          : body.data?.encoding === "base64" ? <p>这不是可直接阅读的文本资料。</p>
            : <pre>{body.data?.content}</pre>}
      {body.data?.truncated ? <p role="status">正文已按读取上限截断。</p> : null}
    </section> : null}
    {error ? <p role="alert">{error}</p> : null}
  </details>;
}
