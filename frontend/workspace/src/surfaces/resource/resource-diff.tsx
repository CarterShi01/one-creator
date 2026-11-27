import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { changeHistoryApi, changeHistoryKeys } from "@/query/change-history.api";
import type { ChangeDelta, ChangeDiffSegment, ChangeVersionInfo } from "@/query/views/change-history";
import { getPlatformBridge } from "@/platform/runtime";
import { Dialog } from "@/ui/primitives";

function message(error: unknown): string {
  return error instanceof Error ? error.message : "暂时读不到这两个版本。";
}

function versionLabel(version: ChangeVersionInfo | null): string {
  if (!version) return "版本证据不可用";
  if (!version.exists) return "不存在";
  const newline = version.newline ? ` · ${version.newline.toUpperCase()}` : "";
  const final = version.finalNewline === false ? " · 末尾无换行" : "";
  return `${version.size.toLocaleString()} B${version.encoding ? ` · ${version.encoding}` : ""}${newline}${final}`;
}

async function saveVersion(name: string, bytes: Uint8Array): Promise<void> {
  const bridge = getPlatformBridge();
  if (bridge.capabilities.fileSave) {
    await bridge.saveFile({ suggestedName: name, type: "application/octet-stream", bytes });
    return;
  }
  const href = URL.createObjectURL(new Blob([bytes as BlobPart], { type: "application/octet-stream" }));
  try {
    const anchor = document.createElement("a");
    anchor.href = href;
    anchor.download = name;
    anchor.click();
  } finally {
    URL.revokeObjectURL(href);
  }
}

function DiffSegment({ operationId, deltaId, segment }: {
  readonly operationId: string; readonly deltaId: string; readonly segment: ChangeDiffSegment;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function download(side: "before" | "after") {
    setBusy(true); setError("");
    try {
      const bytes = await changeHistoryApi.download(operationId, deltaId, side, segment.index);
      const path = side === "before" ? segment.beforePath : segment.afterPath;
      await saveVersion(`${side}-${path.split("/").at(-1) || "version.bin"}`, bytes);
    } catch (failure) {
      setError(message(failure));
    } finally {
      setBusy(false);
    }
  }
  return <section className="oc-change-diff__segment" aria-label={`版本段 ${segment.index + 1}`}>
    <h3>版本段 {segment.index + 1}</h3>
    {segment.beforePath ? <p><code>{segment.beforePath}</code>
      {segment.afterPath !== segment.beforePath ? <> → <code>{segment.afterPath}</code></> : null}</p> : null}
    <dl className="oc-change-diff__versions">
      {(["before", "after"] as const).map((side) => <div key={side}>
        <dt>{side === "before" ? "之前" : "之后"}</dt><dd>{versionLabel(segment[side])}
          {segment[side]?.digest ? <code title={segment[side]?.digest ?? ""}>{segment[side]?.digest}</code> : null}
          {segment[side]?.exists && segment[side]?.digest
            ? <button type="button" disabled={busy} onClick={() => void download(side)}>下载此版本</button> : null}
        </dd>
      </div>)}
    </dl>
    {segment.kind === "text" ? segment.unified
      ? <pre className="oc-change-diff__text"><code>{segment.unified.split("\n").map((line, index) =>
        <span key={index} data-change={line.startsWith("+") ? "add" : line.startsWith("-") ? "remove" : "context"}>{line || "\u200b"}</span>)}</code></pre>
      : <p>两版正文相同。路径或目录变化在上方单独显示。</p>
      : segment.kind === "structured" ? <ul className="oc-change-diff__fields">{segment.fields.length
        ? segment.fields.map((field) => <li key={field.path}><code>{field.path}</code> · {field.change}
          <pre>{field.beforeExists ? JSON.stringify(field.before, null, 2) : "不存在"}{"\n→\n"}
            {field.afterExists ? JSON.stringify(field.after, null, 2) : "不存在"}</pre></li>)
        : <li>规范化后的结构没有净变化。</li>}</ul>
        : segment.kind === "binary" ? <p>二进制内容，不生成伪文本差异。可下载经过授权的确定版本比较。</p>
          : segment.kind === "too_large" ? <p>超过本次差异计算预算（{segment.reason}）。原始版本仍可下载，没有截断后假装完整。</p>
            : segment.kind === "metadata" ? <p>目录或路径变化；没有可比较的文件正文。</p>
              : <p role="status">版本证据不可用（{segment.reason || "未知原因"}）。不会拿当前磁盘内容冒充历史版本。</p>}
    {segment.truncated ? <p className="oc-change-warning" role="status">差异已达到输出预算，仅展示部分；请下载两版查看完整内容。</p> : null}
    {error ? <p role="alert">{error}</p> : null}
  </section>;
}

export function ResourceDiff({ operationId, delta, onClose }: {
  readonly operationId: string; readonly delta: ChangeDelta; readonly onClose: () => void;
}) {
  const [segment, setSegment] = useState(0);
  const [previous, setPrevious] = useState<readonly number[]>([]);
  const query = useQuery({
    queryKey: changeHistoryKeys.diff(operationId, delta.id, segment),
    queryFn: ({ signal }) => changeHistoryApi.diff(operationId, delta.id, segment, signal),
    retry: false, staleTime: 5_000,
  });
  return <Dialog open title="资源改动详情" className="oc-change-diff" onOpenChange={(open) => { if (!open) onClose(); }}>
    <header className="oc-change-diff__header"><div><h2>资源改动详情</h2>
      <p><code>{delta.path}</code>{delta.target !== delta.path ? <> → <code>{delta.target}</code></> : null}</p></div>
      <button type="button" onClick={onClose}>关闭</button></header>
    {(query.data?.interleaved ?? delta.interleaved) ? <p className="oc-change-warning">包含并发穿插。以下仅展示本操作各自的真实版本段，不把其他操作者的修改算作本操作的首末差异。</p> : null}
    {(query.data?.netChange ?? delta.netChange) === "none" ? <p>没有净变化。中间写入与原始历史仍然保留。</p> : null}
    {delta.kind === "resource" ? <p>这是资源 owner 提供的脱敏领域版本，不是可直接恢复的磁盘 JSON 文件。</p> : null}
    {query.isError ? <p role="alert">{message(query.error)} <button type="button" onClick={() => void query.refetch()}>重试读取</button></p>
      : query.isPending ? <p role="status">正在读取确定版本…</p>
        : query.data.segments.map((edge) => <DiffSegment key={`${delta.id}:${edge.index}`} operationId={operationId} deltaId={delta.id} segment={edge} />)}
    <nav className="oc-change-diff__pages" aria-label="版本段分页">
      {previous.length ? <button type="button" onClick={() => {
        setSegment(previous.at(-1)!); setPrevious((pages) => pages.slice(0, -1));
      }}>上一组版本段</button> : null}
      {!query.isError && query.data?.nextSegment !== null && query.data?.nextSegment !== undefined
        ? <button type="button" onClick={() => {
          setPrevious((pages) => [...pages, segment]); setSegment(query.data!.nextSegment!);
        }}>下一组版本段</button> : null}
    </nav>
  </Dialog>;
}
