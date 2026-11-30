import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { DraftRecord } from "@oc/contract/sharing";
import { sharingApi } from "@/query/sharing.api";
import { sharingQueries } from "@/query/sharing.queries";
import { DRAFT_FILE_BYTES, draftAgentTask, draftFileEditRequest, sharingFailure } from "@/query/sharing-model";
import { useOperationMutation } from "@/query/operation-mutation";
import { getPlatformBridge } from "@/platform/runtime";

export function DraftFileEditor({ draft, path, editable, onSaved, onClose, onDirty }: {
  readonly draft: DraftRecord;
  readonly path: string;
  readonly editable: boolean;
  readonly onSaved: (draft: DraftRecord) => void;
  readonly onClose: () => void;
  readonly onDirty: (dirty: boolean) => void;
}) {
  const read = useQuery(sharingQueries.draftFile(draft.id, path, draft.revision));
  const [editing, setEditing] = useState(false), [body, setBody] = useState("");
  const [copyNotice, setCopyNotice] = useState("");
  const file = read.data;
  const dirty = editing && body !== file?.content;
  const size = new TextEncoder().encode(body).length;
  useEffect(() => { onDirty(dirty); return () => onDirty(false); }, [dirty, onDirty]);
  const save = useOperationMutation({
    mutationFn: () => {
      if (!file || !editable) throw new Error("请先保存正文和收件人修改，再编辑附件。");
      return sharingApi.editDraftFile(draftFileEditRequest(draft, file, body));
    },
    retry: false,
    onSuccess: (value) => { setEditing(false); onSaved(value.draft); },
  });
  const canEdit = file && editable && file.editable && file.encoding === "utf-8" && !file.truncated
    && file.size <= DRAFT_FILE_BYTES && file.draft_revision === draft.revision;
  return <section className="oc-sharing-file" aria-label="草稿附件文件预览与编辑">
    <h3>草稿附件：{path}</h3>
    <p>这里改的只是草稿里的这份附件，来源的项目或团队不会被改动。保存后草稿进入新的一版，发送前需要重新核对。</p>
    {read.isPending ? <p role="status">正在读取附件…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button type="button" onClick={() => void read.refetch()}>重新读取附件</button></p> : null}
    {file ? <>
      <p title={`校验码 ${file.sha256}`}>草稿第 {file.draft_revision} 版 · {file.size} B</p>
      {file.truncated ? <p role="alert">文件超过 1 MiB，这里只显示开头一部分。这不是完整内容，不能在这里修改。</p> : null}
      {file.encoding === "base64" ? <p>这是二进制附件（如图片或压缩包），不能在这里查看或修改；可以下载附件后在本机检查。</p>
        : editing ? <form className="oc-sharing-form" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
          <label>草稿附件文本<textarea rows={16} value={body} disabled={save.isPending} onChange={(event) => setBody(event.target.value)} /></label>
          <p>{size} / {DRAFT_FILE_BYTES} 字节</p>
          {size > DRAFT_FILE_BYTES ? <p role="alert">文本超过了可保存的大小。请删减后再保存，不会替你截断。</p> : null}
          <div className="oc-sharing-actions"><button type="submit" className="primary" disabled={save.isPending || !dirty || !canEdit || size > DRAFT_FILE_BYTES}>保存到同一份草稿附件</button>
            <button type="button" disabled={save.isPending} onClick={() => setEditing(false)}>放弃文件修改</button></div>
        </form> : <><pre className="oc-sharing-body">{file.content}</pre>
          <button type="button" disabled={!canEdit} onClick={() => { setBody(file.content); setEditing(true); }}>编辑此草稿附件文本</button></>}
      {!canEdit && file.encoding === "utf-8" && !file.truncated ? <p>现在不能修改这份附件：草稿可能已发送、刚被改过，或正文和收件人还有未保存的修改。</p> : null}
    </> : null}
    {save.isError ? <p role="alert">{sharingFailure(save.error)} 请重新读取后再试；不会覆盖别处刚做的修改。</p> : null}
    <button type="button" disabled={dirty || save.isPending || !canEdit} onClick={() => {
      void getPlatformBridge().copyText(draftAgentTask(draft, `只修改草稿附件「${path}」，使用 read-draft-file 读取后通过 edit-draft-file 和 expected_revision 保存，不改来源对象。`))
        .then(() => setCopyNotice("已复制给 Agent 的一句话；没有复制文件内容，分享也没有发出。"),
          (error: unknown) => setCopyNotice(sharingFailure(error)));
    }}>复制给 Agent 修改这份附件</button>
    {copyNotice ? <p role="status">{copyNotice}</p> : null}
    <button type="button" disabled={save.isPending} onClick={onClose}>{dirty ? "放弃文件修改并关闭预览" : "关闭附件预览"}</button>
  </section>;
}
