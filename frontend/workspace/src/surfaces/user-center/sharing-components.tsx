import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { ImportPreview, ImportResult, ShareAttachment, ShareLocalRecord, SharingCommittedFailure, SharingStatus } from "@oc/contract/sharing";
import { useOperationMutation } from "@/query/operation-mutation";
import { sharingApi } from "@/query/sharing.api";
import {
  authoritativeSharingRefusal, canRetryAcceptedTeamPreview, importCanCommit, importNeedsLocalReview,
  shareLocalLabel, shareLocalNeedsReview, shareLocalProjectSlug, shareLocalReviewMessage,
  sharingCommittedFailure, sharingCommittedMessage, sharingFailure, storedImportResult,
} from "@/query/sharing-model";
import { sharingKeys } from "@/query/sharing.queries";

const IMPORT_STATUS: Readonly<Record<string, string>> = {
  imported: "已导入", partial: "只导入了一部分", failed: "没有导入成功", draft: "已建立草案", pending: "等你决定",
};
const FILE_ACTION: Readonly<Record<string, string>> = {
  create: "新增", add: "新增", update: "更新", replace: "替换", skip: "跳过", unchanged: "不变", conflict: "冲突",
};

export function ByteSize({ value }: { readonly value: number }) {
  return <>{value < 1024 ? `${value} B` : value < 1024 * 1024 ? `${(value / 1024).toFixed(1)} KiB` : `${(value / (1024 * 1024)).toFixed(2)} MiB`}</>;
}

export function SharingAvailability({ status }: { readonly status: SharingStatus }) {
  return <div className="oc-sharing-note" role="status">
    <p>{status.can_send ? `发送账号：${status.account?.display_name || status.account?.email || status.account?.id || "已验证的账号"}`
      : "现在还不能发送分享；写草稿、改草稿和浏览专家市场不受影响。"}</p>
    {!status.can_send && status.reason ? <p>原因：{status.reason}</p> : null}
    <p>草稿只保存在这台 OC 上。只有你亲自点了发送，那一次的正文和附件才会上传到官方分享服务。</p>
    <p>每次分享的上限：附件 <ByteSize value={status.limits.package_bytes} />，正文 <ByteSize value={status.limits.body_bytes} />，
      收件人 {status.limits.recipients} 位。超出会直接提示，不会悄悄截断。</p>
  </div>;
}

export function AttachmentScope({ attachments, onOpenFile, fileButtonsDisabled = false }: {
  readonly attachments: readonly ShareAttachment[];
  readonly onOpenFile?: (path: string) => void;
  readonly fileButtonsDisabled?: boolean;
}) {
  return <section className="oc-sharing-scope" aria-label="附件内容">
    <h3>附件内容</h3>
    {!attachments.length ? <p role="alert">这份草稿还没有附件，不能发送。</p> : null}
    {attachments.map((attachment, index) => <details key={`${attachment.digest}:${index}`} open={attachments.length === 1}>
      <summary>{attachment.name} · <ByteSize value={attachment.size} /> · {attachment.file_count} 个文件</summary>
      <details><summary>校验信息</summary><dl><div><dt>来源</dt><dd><code>{attachment.source_ref}</code></dd></div>
        <div><dt>来源版本</dt><dd><code>{attachment.source_revision}</code></dd></div>
        <div><dt>附件校验码</dt><dd><code>{attachment.digest}</code></dd></div></dl></details>
      <ul>{attachment.files.map((file) => <li key={file.path}><code>{file.path}</code> · <ByteSize value={file.size} />
        {onOpenFile ? <button type="button" disabled={fileButtonsDisabled} onClick={() => onOpenFile(file.path)}>查看 / 修改 {file.path}</button> : null}
        <small title={`校验码 ${file.sha256}`}>{file.media_type}</small></li>)}</ul>
      {attachment.draft_edits?.length ? <p>你在草稿里改过：{attachment.draft_edits.join("、")}。来源没有被改动。</p> : null}
    </details>)}
    <p>只会发出上面列出的文件。发送前请自己看一遍有没有密码、密钥、个人信息或不相干的内容；OC 不会替你检查这些。</p>
  </section>;
}

export function CommittedSharingNotice({ failure, preview, onVerify, verifyLabel }: {
  readonly failure: SharingCommittedFailure;
  readonly preview?: Pick<ImportPreview, "id" | "digest">;
  readonly onVerify: () => void;
  readonly verifyLabel: string;
}) {
  const result = failure.result;
  return <section role="alert" aria-label="结果待确认" className="oc-sharing-note">
    <h3>已经生效，但结果还没确认回来</h3>
    <p>{sharingCommittedMessage(failure)}</p>

    {result?.kind === "project" || result?.kind === "team" ? <>
      {result.project_ref ? <p>涉及的项目：<code>{result.project_ref}</code></p> : null}
            {result.status === "partial" ? <p>只完成了一部分。请对照下面已写入的内容确认，不要当作全部完成。</p> : null}
      {result.message ? <p>{result.message}</p> : null}
      {result.draft_ids?.length ? <p>已建立的团队草案：{result.draft_ids.join("、")}</p> : null}
      {result.written ? <details open><summary>已写入 {result.written.length} 个文件</summary><ul>{result.written.map((path) => <li key={path}><code>{path}</code></li>)}</ul></details> : null}
    </> : null}
    <details><summary>诊断信息</summary>
      {result?.kind === "share" ? <p>分享 <code>{result.share_id}</code> · 发送 <code>{result.intent_id}</code></p> : null}
      {result?.kind === "project" || result?.kind === "team" ? result.status ? <p>状态 <code>{result.status}</code></p> : null : null}
      {preview ? <p>预览 <code>{preview.id}</code> · 校验码 <code>{preview.digest}</code></p> : null}
      <p>代码 <code>{failure.error}</code> · {failure.retry_safe ? "可以安全重试" : "不要直接重试"}</p></details>
    <button type="button" onClick={onVerify}>{verifyLabel}</button>
  </section>;
}

export function ShareLocalStatus({ local, onNavigate, compact = false }: {
  readonly local: ShareLocalRecord | undefined;
  readonly onNavigate: (href: string) => void;
  readonly compact?: boolean;
}) {
  const project = shareLocalProjectSlug(local);
  const label = shareLocalLabel(local);
  if (compact) return <div className="oc-sharing-local-summary">
    <span>这台 OC：{label}{local?.preview_expired ? " · 预览已到期" : ""}</span>
    {project ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project}` })}`)}>
      {local?.state === "imported" ? "打开导入的项目" : "去看这个项目"}</button> : null}
  </div>;
  return <section aria-label="在这台 OC 上的状态">
    <h2>在这台 OC 上：{label}</h2>
    <p>这里说的只是这台 OC。你在另一台 OC 上导入过，不代表这里也导入了。</p>
    {local ? <>
            {shareLocalNeedsReview(local) ? <p role="alert">{shareLocalReviewMessage(local)}</p> : null}
      {local.preview_expired ? <p>上次的预览已到期。已经导入的内容不受影响；需要时可以重新预览。</p> : null}
      {local.result ? <><p>上次的结果：{local.result.kind === "team" ? "团队" : "项目"} · {IMPORT_STATUS[local.result.status] ?? local.result.status}</p>
        {local.result.message ? <p>{local.result.message}</p> : null}</> : null}
      {local.package_digest || local.preview_id ? <details><summary>校验信息</summary><p>OC <code>{local.instance_id}</code>{local.preview_id ? <> · 预览 <code>{local.preview_id}</code></> : null}{local.package_digest ? <> · 附件校验码 <code>{local.package_digest}</code></> : null}</p></details> : null}
      {project ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project}` })}`)}>
        {local.state === "imported" ? "打开导入的项目" : "去看这个项目"}</button>
        : shareLocalNeedsReview(local) ? <div className="oc-sharing-actions">
          <button type="button" onClick={() => onNavigate("/cockpit?v=projects")}>去看项目列表</button>
          <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>去看我的团队</button>
        </div> : null}
    </> : <p>没有读到这台 OC 上的状态，所以不确定是否导入过；请重新读取。</p>}
  </section>;
}

export function ImportReview({ preview, local, onClose, onNavigate, onCommitted }: {
  readonly preview: ImportPreview;
  readonly local?: ShareLocalRecord | undefined;
  readonly onClose: () => void;
  readonly onNavigate: (href: string) => void;
  readonly onCommitted?: () => void;
}) {
  const client = useQueryClient();
  const [appliedResult, setResult] = useState<ImportResult | null>(null);
  const [wasReplayed, setReplayed] = useState(false);
  const savedResult = storedImportResult(preview, local);
  const result = appliedResult || savedResult;
  const replayed = wasReplayed || Boolean(savedResult);
  const localReview = importNeedsLocalReview(preview, local);
  const [reviewed] = useState({ id: preview.id, digest: preview.digest });
  const [committed, setCommitted] = useState<SharingCommittedFailure | null>(null);
  const [retryBlocked, setRetryBlocked] = useState(false);
  const invalidate = async () => {
    onCommitted?.();
    await Promise.all([sharingKeys.all, ["space"], ["operations"]].map((queryKey) => client.invalidateQueries({ queryKey })));
  };
  const commit = useOperationMutation({
    mutationFn: () => {
      if (preview.id !== reviewed.id || preview.digest !== reviewed.digest) throw new Error("预览已经变了，请按新的预览重新确认。");
      if (committed) {
        if (retryBlocked || !canRetryAcceptedTeamPreview(committed, reviewed, preview)) throw new Error("这次导入已经生效，请先去看结果，不要再导入一次。");
      } else if (result || !importCanCommit(preview, Date.now(), local)) throw new Error("这份预览已经处理过或不能再用，不能再次导入。");
      return sharingApi.commitImport(reviewed);
    },
    retry: false,
    onSuccess: async (value) => {
      setResult(value.result);
      setReplayed(value.replayed === true);
      setCommitted(null); setRetryBlocked(false);
      await invalidate();
    },
    onError: async (error) => {
      setRetryBlocked(authoritativeSharingRefusal(error));
      const outcome = sharingCommittedFailure(error);
      if (outcome) { setCommitted(outcome); await invalidate(); }
    },
  });
  const resetCommit = commit.reset;
  useEffect(() => {
    if (committed && savedResult && ["imported", "partial"].includes(savedResult.status)
      && local?.preview_id === reviewed.id && ["imported", "partial"].includes(local.state)) {
      setResult(savedResult); setCommitted(null); resetCommit();
    }
  }, [committed, savedResult, local, reviewed.id, resetCommit]);
  const project = result?.project_ref?.startsWith("project://") ? result.project_ref.slice("project://".length) : "";
  const committedProject = committed?.result?.kind === "project" ? committed.result.project_ref : undefined;
  const verify = () => {
    const slug = committedProject?.startsWith("project://") ? committedProject.slice("project://".length) : preview.target_slug;
    onNavigate(preview.kind === "team" ? "/cockpit?v=team"
      : slug ? `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${slug}` })}` : "/cockpit?v=projects");
  };
  return <section className="oc-sharing-import" aria-label="导入预览">
    <h2>{committed ? "确认导入结果" : result ? "导入结果" : localReview ? "确认导入结果" : preview.kind === "team" ? "加入团队前核对" : "导入为新项目前核对"}</h2>
    <p>来源：<code>{preview.source_ref}</code>{preview.target_slug ? <> · 将导入为项目：<strong>{preview.target_slug}</strong></> : null}</p>
    {savedResult ? <p role="status">这份预览已经导入过，下面是当时的结果；不会再导入一次。</p> : null}
    {localReview && !result ? <p role="alert">这份预览之前处理过，结果还没确认。请先去看结果，不要当作一次新的导入。</p> : null}
    <p>预览只是给你看：不会运行任何东西，不会启动 Agent，也不会给任何工具授权。
      {preview.kind === "team" ? "加入后会先成为团队草案，你在「我的团队」里接纳之后成员才可用。" : "不会覆盖已有的同名项目。"}</p>
    <details open><summary>{result || localReview || committed ? "此预览涉及" : "将处理"} {preview.files.length} 个文件</summary><ul>{preview.files.map((file) =>
      <li key={file.path} title={`校验码 ${file.sha256}`}><code>{file.path}</code> · {FILE_ACTION[file.action] ?? file.action} · <ByteSize value={file.size} /></li>)}</ul></details>
    <h3>需要先具备的</h3>
    {preview.dependencies.length ? <ul>{preview.dependencies.map((dependency) => <li key={dependency.ref}>
      {dependency.resolved ? "已具备" : "缺少，暂时不能加入"}：<code>{dependency.ref}</code></li>)}</ul> : <p>不需要别的前置内容。</p>}
    {preview.conflicts.length ? result || localReview ? <details><summary>当时预览里的提示</summary><ul>{preview.conflicts.map((conflict, index) => <li key={index}>{conflict}</li>)}</ul></details>
      : <div role="alert"><h3>冲突</h3><ul>{preview.conflicts.map((conflict, index) => <li key={index}>{conflict}</li>)}</ul></div> : null}
    {!preview.can_commit && !result && !localReview ? <p role="alert">现在还不能导入，请先处理上面缺少的内容或冲突。</p> : null}
    <p>预览有效至 {preview.expires_at}</p>
    {committed ? <>
      <CommittedSharingNotice failure={committed} preview={reviewed} onVerify={verify} verifyLabel="去看导入结果" />
      {canRetryAcceptedTeamPreview(committed, reviewed, preview) ? <button type="button" className="primary" disabled={commit.isPending || retryBlocked}
        onClick={() => commit.mutate()}>{commit.isPending ? "正在重试…" : "重试让新成员生效"}</button> : null}
      {retryBlocked ? <p role="alert">重试被拒绝了。已经生效的改动不会因此撤销；请先确认你的权限和导入结果。</p> : null}
    </> : result ? <div role={result.status === "partial" ? "alert" : "status"}><h3>结果：{IMPORT_STATUS[result.status] ?? result.status}</h3>
      {replayed ? <p>这是上次导入的结果，没有再导入一次。</p> : null}
      {result.status === "partial" ? <p>只导入了一部分。项目先处于暂停状态；请对照下面已写入的文件和原因，再决定怎么处理。</p> : null}
      <p>{result.message || (result.draft_ids?.length ? "已建立团队草案，等你在「我的团队」里决定。" : "请打开导入结果检查一遍。")}</p>
      {result.written ? <details open><summary>已写入 {result.written.length} 个文件</summary><ul>{result.written.map((path) => <li key={path}><code>{path}</code></li>)}</ul></details> : null}
      {result.draft_ids?.length ? <p>草案：{result.draft_ids.join("、")}</p> : null}
      {project ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project}` })}`)}>打开这个项目</button>
        : result.kind === "team" ? <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>查看我的团队与待决定</button> : null}
    </div> : <button type="button" className="primary" disabled={commit.isPending || !importCanCommit(preview, Date.now(), local)}
      onClick={() => commit.mutate()}>{commit.isPending ? "正在导入…" : preview.kind === "team" ? "加入我的团队" : "导入为新项目"}</button>}
    {commit.isError && !sharingCommittedFailure(commit.error) ? <p role="alert">{sharingFailure(commit.error)} 这里不会自动重试；请先确认是否已经导入。</p> : null}
    {!committed ? <button type="button" disabled={commit.isPending} onClick={onClose}>关闭预览</button> : null}
  </section>;
}
