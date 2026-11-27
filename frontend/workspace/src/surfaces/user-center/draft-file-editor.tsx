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
    <p>只编辑当前草稿的附件副本，不修改来源 Project / Team。保存会更新同一草稿 revision 与包 digest，旧发送确认作废；来源引用和来源版本仍记录最初来源，不证明附件与源码相同。</p>
    {read.isPending ? <p role="status">正在读取本实例附件文件…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button type="button" onClick={() => void read.refetch()}>重新读取附件</button></p> : null}
    {file ? <>
      <p>草稿 revision {file.draft_revision} · {file.size} B · SHA256 <code>{file.sha256}</code></p>
      {file.truncated ? <p role="alert">文件超过 1 MiB 读取预算，仅显示部分文本（如可读）。这不是完整内容，不能文本编辑。</p> : null}
      {file.encoding === "base64" ? <p>这是二进制附件，不显示为文本，也不提供文本编辑。</p>
        : editing ? <form className="oc-sharing-form" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
          <label>草稿附件文本<textarea rows={16} value={body} disabled={save.isPending} onChange={(event) => setBody(event.target.value)} /></label>
          <p>UTF-8：{size} / {DRAFT_FILE_BYTES} 字节</p>
          {size > DRAFT_FILE_BYTES ? <p role="alert">文本超过编辑预算，不会截断后保存。</p> : null}
          <div className="oc-sharing-actions"><button type="submit" className="primary" disabled={save.isPending || !dirty || !canEdit || size > DRAFT_FILE_BYTES}>保存到同一份草稿附件</button>
            <button type="button" disabled={save.isPending} onClick={() => setEditing(false)}>放弃文件修改</button></div>
        </form> : <><pre className="oc-sharing-body">{file.content}</pre>
          <button type="button" disabled={!canEdit} onClick={() => { setBody(file.content); setEditing(true); }}>编辑此草稿附件文本</button></>}
      {!canEdit && file.encoding === "utf-8" && !file.truncated ? <p>此附件当前只读；可能是草稿已冻结、版本已变化，或尚有未保存的正文 / 收件人修改。</p> : null}
    </> : null}
    {save.isError ? <p role="alert">{sharingFailure(save.error)} 请重新读取并核对，不会覆盖新 revision。</p> : null}
    <button type="button" disabled={dirty || save.isPending || !canEdit} onClick={() => {
      void getPlatformBridge().copyText(draftAgentTask(draft, `只修改草稿附件「${path}」，使用 read-draft-file 读取后通过 edit-draft-file 和 expected_revision 保存，不改来源对象。`))
        .then(() => setCopyNotice("已复制资源 ref、revision 和此附件的修改任务，没有复制文件内容或发送。"),
          (error: unknown) => setCopyNotice(sharingFailure(error)));
    }}>复制此附件的 Agent 修改任务</button>
    {copyNotice ? <p role="status">{copyNotice}</p> : null}
    <button type="button" disabled={save.isPending} onClick={onClose}>{dirty ? "放弃文件修改并关闭预览" : "关闭附件预览"}</button>
  </section>;
}
