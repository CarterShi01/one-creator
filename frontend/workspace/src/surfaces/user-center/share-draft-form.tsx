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
    <p>为「{title}」生成保存在当前私有实例的分享草稿，不会发送或上传官方。</p>
    <p>来源：<code>{sourceRef}</code></p>
    {kind === "project" ? <label>导出范围（每行一个项目内相对路径）<textarea rows={5} value={paths} onChange={(event) => setPaths(event.target.value)}
      placeholder="留空：由 Project owner 导出此项目允许分享的范围" /></label>
      : <p>导出所选成员及 owner 允许携带的定义和依赖，不导出正在运行的 Agent 会话。具体文件在草稿内核对。</p>}
    {kind === "project" ? <p>笔记 / 资料保留 notes/、resources/ 路径；长期文档按 documents/类型/路径导出（例如 design/a.md 对应 documents/design/a.md）。</p> : null}
    <p>下一步进入发件箱，核对资源包文件清单、固定来源版本、正文、收件人和隐私；只有你亲自确认才发送。</p>
    {create.isError ? <p role="alert">{sharingFailure(create.error)}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" className="primary" disabled={create.isPending}>
      {create.isPending ? "正在生成本地快照…" : "生成本地草稿"}</button><button type="button" disabled={create.isPending} onClick={onCancel}>取消</button></div>
  </form>;
}
