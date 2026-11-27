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

export function ByteSize({ value }: { readonly value: number }) {
  return <>{value < 1024 ? `${value} B` : value < 1024 * 1024 ? `${(value / 1024).toFixed(1)} KiB` : `${(value / (1024 * 1024)).toFixed(2)} MiB`}</>;
}

export function SharingAvailability({ status }: { readonly status: SharingStatus }) {
  return <div className="oc-sharing-note" role="status">
    <p>{status.can_send ? `发送账号：${status.account?.display_name || status.account?.email || status.account?.id || "服务端已验证账号"}`
      : "分享发送尚不可用；仍可在本实例生成、编辑草稿和查看离线精选目录。"}</p>
    {!status.can_send && status.reason ? <p>服务端原因：<code>{status.reason}</code></p> : null}
    <p>草稿只保存在当前私有实例：<code>{status.instance_id || "服务端未提供实例标识"}</code>，不会跨实例自动同步。
      只有你亲自发送后，本次正文与资源包才会上传官方分享服务。</p>
    <p>当前上限：资源包 <ByteSize value={status.limits.package_bytes} />，正文 <ByteSize value={status.limits.body_bytes} />，
      {status.limits.recipients} 个收件账号；超限会明确拒绝，不会截断后假装完整。</p>
  </div>;
}

export function AttachmentScope({ attachments, onOpenFile, fileButtonsDisabled = false }: {
  readonly attachments: readonly ShareAttachment[];
  readonly onOpenFile?: (path: string) => void;
  readonly fileButtonsDisabled?: boolean;
}) {
  return <section className="oc-sharing-scope" aria-label="附件范围与来源版本">
    <h3>附件范围与来源版本</h3>
    {!attachments.length ? <p role="alert">草稿尚无可核对的资源包，不能发送。</p> : null}
    {attachments.map((attachment, index) => <details key={`${attachment.digest}:${index}`} open={attachments.length === 1}>
      <summary>{attachment.name} · <ByteSize value={attachment.size} /> · {attachment.file_count} 个文件</summary>
      <dl><div><dt>来源</dt><dd><code>{attachment.source_ref}</code></dd></div>
        <div><dt>固定版本</dt><dd><code>{attachment.source_revision}</code></dd></div>
        <div><dt>包摘要</dt><dd><code>{attachment.digest}</code></dd></div></dl>
      <ul>{attachment.files.map((file) => <li key={file.path}><code>{file.path}</code> · <ByteSize value={file.size} />
        {onOpenFile ? <button type="button" disabled={fileButtonsDisabled} onClick={() => onOpenFile(file.path)}>预览 / 编辑 {file.path}</button> : null}
        <small>{file.media_type} · SHA256 {file.sha256}</small></li>)}</ul>
      {attachment.draft_edits?.length ? <p>草稿内独立编辑：{attachment.draft_edits.join("、")}。源对象未因此修改。</p> : null}
    </details>)}
    <p>范围以以上清单为准，不是整实例备份。附件可在草稿内独立编辑，来源版本仍是最初来源记录；以当前包摘要与文件 SHA256 为准。
      请检查凭据、个人信息和无关内容；文件清单不代表已完成敏感信息扫描。</p>
  </section>;
}

export function CommittedSharingNotice({ failure, preview, onVerify, verifyLabel }: {
  readonly failure: SharingCommittedFailure;
  readonly preview?: Pick<ImportPreview, "id" | "digest">;
  readonly onVerify: () => void;
  readonly verifyLabel: string;
}) {
  const result = failure.result;
  return <section role="alert" aria-label="更改已经发生" className="oc-sharing-note">
    <h3>更改已经发生，回执尚未完成</h3>
    <p>{sharingCommittedMessage(failure)}</p>
    {result?.kind === "share" ? <dl><div><dt>share_id</dt><dd><code>{result.share_id}</code></dd></div>
      <div><dt>intent_id</dt><dd><code>{result.intent_id}</code></dd></div></dl> : null}
    {result?.kind === "project" || result?.kind === "team" ? <>
      {result.project_ref ? <p>既有目标：<code>{result.project_ref}</code></p> : null}
      {result.status ? <p>领域状态：{result.status}</p> : null}
      {result.status === "partial" ? <p>仅部分更改已发生；请核对已写内容和目标状态，不要当作全部完成。</p> : null}
      {result.message ? <p>{result.message}</p> : null}
      {result.draft_ids?.length ? <p>既有草案：{result.draft_ids.join("、")}</p> : null}
      {result.written ? <details open><summary>已写文件 · {result.written.length}</summary><ul>{result.written.map((path) => <li key={path}><code>{path}</code></li>)}</ul></details> : null}
    </> : null}
    {preview ? <p>原 preview_id：<code>{preview.id}</code> · digest：<code>{preview.digest}</code></p> : null}
    <p>服务器代码：<code>{failure.error}</code> · committed=true · retry_safe={String(failure.retry_safe)}</p>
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
    <span>本实例{local ? ` ${local.instance_id}` : ""}：{label}{local?.preview_expired ? " · 预览已到期" : ""}</span>
    {project ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project}` })}`)}>
      {local?.state === "imported" ? "打开本实例项目" : "核对本实例项目"}</button> : null}
  </div>;
  return <section aria-label="当前实例接收状态">
    <h2>当前实例：{label}</h2>
    <p>这是当前私有实例的 SQL 记录，不上传中心；A 实例已导入不代表 B 实例已导入。</p>
    {local ? <>
      <p>接收实例：<code>{local.instance_id}</code>{local.preview_id ? <> · 原预览：<code>{local.preview_id}</code></> : null}</p>
      {shareLocalNeedsReview(local) ? <p role="alert">{shareLocalReviewMessage(local)}</p> : null}
      {local.preview_expired ? <p>本地预览已到期；既有导入不会因此撤销。先读取本地回执，不自动重新下载或复制。</p> : null}
      {local.result ? <><p>本地回执：{local.result.kind} / {local.result.status}{local.result.revision != null ? ` · 版本 ${local.result.revision}` : ""}</p>
        {local.result.message ? <p>{local.result.message}</p> : null}</> : null}
      {local.package_digest ? <p>本地资源包：<code>{local.package_digest}</code></p> : null}
      {project ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project}` })}`)}>
        {local.state === "imported" ? "打开本实例项目" : "核对本实例项目"}</button>
        : shareLocalNeedsReview(local) ? <div className="oc-sharing-actions">
          <button type="button" onClick={() => onNavigate("/cockpit?v=projects")}>核对本实例项目列表</button>
          <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>核对我的团队</button>
        </div> : null}
    </> : <p>当前响应未提供本实例状态，不能据此推断是否已导入；请重新读取。</p>}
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
      if (preview.id !== reviewed.id || preview.digest !== reviewed.digest) throw new Error("显示的预览已改变，不能借用另一版确认。");
      if (committed) {
        if (retryBlocked || !canRetryAcceptedTeamPreview(committed, reviewed, preview)) throw new Error("更改已经发生，只能先核对既有目标，不能重新导入。");
      } else if (result || !importCanCommit(preview, Date.now(), local)) throw new Error("本实例已有结果、待核对更改或预览不可用；不能再次提交。");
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
    <h2>{committed ? "本实例导入状态核对" : result ? "本实例导入回执" : localReview ? "本实例导入状态核对" : preview.kind === "team" ? "加入团队前核对" : "导入为新项目前核对"}</h2>
    <p>来源：<code>{preview.source_ref}</code>{preview.target_slug ? <> · 目标项目：<strong>{preview.target_slug}</strong></> : null}</p>
    {savedResult ? <p role="status">正在读取本实例已有回执，当前预览只读，不会再次导入。</p> : null}
    {localReview && !result ? <p role="alert">原预览在本实例已有待核对处理记录，当前只读；请先核对既有目标，不把它当作一次新的导入。</p> : null}
    <p>预览不执行技能、不启动 Agent、不授予外部工具权限，也不自动安装原生插件。
      {preview.kind === "team" ? "团队变更通过现有原生图预览与人工接受路径；若返回草稿，不代表成员已经可用。" : "不会覆盖现有同名项目。"}</p>
    <details open><summary>{result || localReview || committed ? "此预览涉及" : "将处理"} {preview.files.length} 个文件</summary><ul>{preview.files.map((file) =>
      <li key={file.path}><code>{file.path}</code> · {file.action} · <ByteSize value={file.size} /><small>SHA256 {file.sha256}</small></li>)}</ul></details>
    <h3>依赖与兼容</h3>
    {preview.dependencies.length ? <ul>{preview.dependencies.map((dependency) => <li key={dependency.ref}>
      {dependency.resolved ? "已满足" : "缺失（阻止加入）"}：<code>{dependency.ref}</code></li>)}</ul> : <p>此包未声明外部依赖；这不自动授予工具权限。</p>}
    {preview.conflicts.length ? result || localReview ? <details><summary>原预览状态说明</summary><ul>{preview.conflicts.map((conflict, index) => <li key={index}>{conflict}</li>)}</ul></details>
      : <div role="alert"><h3>冲突</h3><ul>{preview.conflicts.map((conflict, index) => <li key={index}>{conflict}</li>)}</ul></div> : null}
    {!preview.can_commit && !result && !localReview ? <p role="alert">服务器判定当前预览不能应用，请先解决缺失项或冲突。</p> : null}
    <p>预览有效至 {preview.expires_at} · <code>{preview.digest}</code></p>
    {committed ? <>
      <CommittedSharingNotice failure={committed} preview={reviewed} onVerify={verify} verifyLabel="核对既有导入目标" />
      {canRetryAcceptedTeamPreview(committed, reviewed, preview) ? <button type="button" className="primary" disabled={commit.isPending || retryBlocked}
        onClick={() => commit.mutate()}>{commit.isPending ? "正在重试同一预览…" : "仅重试此预览的热发布"}</button> : null}
      {retryBlocked ? <p role="alert">后续请求已被权威拒绝；既有更改不会因此被撤销，请先核对权限、目标及原预览。</p> : null}
    </> : result ? <div role={result.status === "partial" ? "alert" : "status"}><h3>服务器回执：{result.status}</h3>
      {replayed ? <p>这是同一已应用预览的回执，没有再次导入。</p> : null}
      {result.status === "partial" ? <p>导入仅部分完成，不是全部成功。目标项目保留为暂停状态；请核对下列已写文件和服务器原因，再在桌面处理。</p> : null}
      <p>{result.message || (result.draft_ids?.length ? "已建立团队草稿，尚需在我的团队里决定。" : "请按回执检查目标资源。")}</p>
      {result.written ? <details open><summary>服务器已写入 {result.written.length} 个文件</summary><ul>{result.written.map((path) => <li key={path}><code>{path}</code></li>)}</ul></details> : null}
      {result.draft_ids?.length ? <p>草稿：{result.draft_ids.join("、")}</p> : null}
      {project ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project}` })}`)}>打开导入项目</button>
        : result.kind === "team" ? <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>查看我的团队与待决定</button> : null}
    </div> : <button type="button" className="primary" disabled={commit.isPending || !importCanCommit(preview, Date.now(), local)}
      onClick={() => commit.mutate()}>{commit.isPending ? "正在提交…" : preview.kind === "team" ? "按此预览加入团队" : "按此预览导入新项目"}</button>}
    {commit.isError && !sharingCommittedFailure(commit.error) ? <p role="alert">{sharingFailure(commit.error)} 不会自动重试；请先核对目标结果。</p> : null}
    {!committed ? <button type="button" disabled={commit.isPending} onClick={onClose}>关闭预览</button> : null}
  </section>;
}
