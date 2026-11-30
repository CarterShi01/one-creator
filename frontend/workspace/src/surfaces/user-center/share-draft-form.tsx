import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { DraftRecord } from "@oc/contract/sharing";
import { useOperationMutation } from "@/query/operation-mutation";
import { sharingApi } from "@/query/sharing.api";
import { projectSharePath, sharingFailure } from "@/query/sharing-model";
import { sharingKeys } from "@/query/sharing.queries";
import { updateConnectionState } from "@/query/connection-state";

export function ShareDraftForm({ sourceRef, title, kind, initialPaths = [], onCreated, onCancel, onSubmitting }: {
  readonly sourceRef: string;
  readonly title: string;
  readonly kind: "project" | "team";
  readonly initialPaths?: readonly string[];
  readonly onCreated: (draft: DraftRecord) => void;
  readonly onCancel: () => void;
  readonly onSubmitting: () => void;
}) {
  const client = useQueryClient();
  const [paths, setPaths] = useState(initialPaths.join("\n"));
  const create = useOperationMutation({
    mutationFn: () => sharingApi.createDraft({
      source_ref: sourceRef,
      ...(kind === "project" && paths.trim() ? { paths: paths.split(/\r?\n/).map((path) => path.trim()).filter(Boolean).map(projectSharePath) } : {}),
    }),
    retry: false,
    onSuccess: async (value) => {
      client.setQueryData(sharingKeys.draft(value.draft.id), value);
      await client.invalidateQueries({ queryKey: sharingKeys.drafts });
      onCreated(value.draft);
    },
    onError: (error) => updateConnectionState({ actionError: sharingFailure(error) }),
  });
  return <form className="oc-sharing-form oc-project-form" onSubmit={(event) => {
    event.preventDefault();
    create.mutate();
    // Account's authorization event may fence this response. The durable
    // result must still be discoverable after the principal is rechecked.
    onSubmitting();
  }}>
    <p>为「{title}」生成一份分享草稿。草稿只保存在这台 OC 上，现在不会发送，也不会上传任何内容。</p>
    <p>来源：<code>{sourceRef}</code></p>
    {kind === "project" ? <label>要分享哪些内容（每行一个文件或文件夹，可不填）<textarea rows={5} value={paths} onChange={(event) => setPaths(event.target.value)}
      placeholder="不填：分享这个项目里允许分享的全部内容" /></label>
      : <p>会带上这位成员的职责、做法和它依赖的内容，不包含任何 Agent 的对话。具体有哪些文件，生成草稿后可以逐个查看。</p>}
    {kind === "project" ? <p>填项目页面里看到的路径，例如 interviews/结论.md。生成草稿后会列出实际带上的文件。</p> : null}
    <p>下一步在发件箱里核对附件、正文和收件人；只有你亲自确认才会发送。</p>
    {create.isError ? <p role="alert">{sharingFailure(create.error)}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" className="primary" disabled={create.isPending}>
      {create.isPending ? "正在生成草稿…" : "生成草稿"}</button><button type="button" disabled={create.isPending} onClick={onCancel}>取消</button></div>
  </form>;
}
