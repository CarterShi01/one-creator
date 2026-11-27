import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { DraftRecord } from "@oc/contract/sharing";
import { sharingApi } from "@/query/sharing.api";
import { sharingQueries } from "@/query/sharing.queries";
import { DRAFT_FILE_BYTES, draftFileEditRequest, sharingFailure } from "@/query/sharing-model";
import { useOperationMutation } from "@/query/operation-mutation";

export function MobileDraftFile({ draft, path, editable, onSaved, onClose, onDirty }: {
  readonly draft: DraftRecord; readonly path: string; readonly editable: boolean;
  readonly onSaved: (draft: DraftRecord) => void; readonly onClose: () => void; readonly onDirty: (dirty: boolean) => void;
}) {
  const read = useQuery(sharingQueries.draftFile(draft.id, path, draft.revision));
  const [editing, setEditing] = useState(false), [body, setBody] = useState("");
  const file = read.data, dirty = editing && body !== file?.content, size = new TextEncoder().encode(body).length;
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  const save = useOperationMutation({
    mutationFn: () => {
      if (!file || !editable) throw new Error("请先保存正文和收件人修改。");
      return sharingApi.editDraftFile(draftFileEditRequest(draft, file, body));
    },
    retry: false,
    onSuccess: (value) => { setEditing(false); onSaved(value.draft); },
  });
  const canEdit = file && editable && file.editable && file.encoding === "utf-8" && !file.truncated
    && file.size <= DRAFT_FILE_BYTES && file.draft_revision === draft.revision;
  return <section className="oc-mobile-next__review" aria-label="草稿附件文件">
    <h3>{path}</h3><p>只编辑草稿附件副本，不修改源项目 / 团队。保存会更新 revision 和 digest，必须重新核对后才能发送；来源版本仍是最初来源记录。</p>
    {read.isPending ? <p role="status">正在读取附件文件…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button onClick={() => void read.refetch()}>重新读取附件</button></p> : null}
    {file ? <><p>revision {file.draft_revision} · {file.size} B · <code>{file.sha256}</code></p>
      {file.truncated ? <p role="alert">超过 1 MiB 预算，只显示部分内容，不能当作完整文件或进行文本编辑。</p> : null}
      {file.encoding === "base64" ? <p>二进制文件，不伪装成可编辑文本。</p> : editing
        ? <form onSubmit={(event) => { event.preventDefault(); save.mutate(); }}><label>草稿附件文本<textarea rows={12} value={body} disabled={save.isPending} onChange={(event) => setBody(event.target.value)} /></label>
          <p>{size} / {DRAFT_FILE_BYTES} 字节</p><button disabled={save.isPending || !dirty || !canEdit || size > DRAFT_FILE_BYTES}>保存到草稿附件</button>
          <button type="button" disabled={save.isPending} onClick={() => setEditing(false)}>放弃文件修改</button></form>
        : <><pre>{file.content}</pre><button disabled={!canEdit} onClick={() => { setBody(file.content); setEditing(true); }}>编辑此草稿文本</button></>}
      {!canEdit && file.encoding === "utf-8" && !file.truncated ? <p>当前版本只读；请先保存正文 / 收件人或重新读取草稿。</p> : null}
    </> : null}
    {save.isError ? <p role="alert">{sharingFailure(save.error)}</p> : null}
    <button type="button" disabled={save.isPending} onClick={onClose}>{dirty ? "放弃文件修改并关闭" : "关闭附件预览"}</button>
  </section>;
}
