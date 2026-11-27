import { useEffect, useState } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import type { DraftRecord, ImportPreview, ImportResult, MailboxFolder, ShareLocalRecord, SharingCommittedFailure, SharingStatus } from "@oc/contract/sharing";
import type { AccountCredential } from "@oc/contract/account";
import { accountCenterApi, accountCenterKeys, accountCenterQueries, revocableAccountCredentials } from "@/query/account-center.api";
import { sharingApi } from "@/query/sharing.api";
import { sharingKeys, sharingQueries } from "@/query/sharing.queries";
import {
  attachmentDigest, draftAgentTask, draftValidation, DRAFT_STATUS_LABEL, importCanCommit, importNeedsLocalReview,
  reviewedSendRequest, shareLocalLabel, shareLocalNeedsReview, shareLocalProjectSlug, shareLocalReviewMessage,
  shareClientHref, sharingCommittedFailure, sharingCommittedMessage, sharingFailure, storedImportResult, type SendReview,
} from "@/query/sharing-model";
import { useOperationMutation } from "@/query/operation-mutation";
import { safeOrigin, serverInfoQueries } from "@/query/server-info.api";
import { getPlatformBridge } from "@/platform/runtime";
import { mobileUserHref, navigateMobileHref, useMobileLocation } from "./mobile-router";
import { useDraftForm } from "@/state/sharing/useDraftForm";
import { MobileDraftFile } from "./MobileDraftFile";
import { useDraftPackageDownload } from "@/state/sharing/useDraftPackageDownload";
import { useShareImportPreview } from "@/state/sharing/useShareImportPreview";
import { ShareLinkControl } from "@/ui/sharing-link";

function MobileLocalStatus({ local, compact = false }: { readonly local: ShareLocalRecord | undefined; readonly compact?: boolean }) {
  const project = shareLocalProjectSlug(local), label = shareLocalLabel(local);
  const openProject = () => navigateMobileHref(`/m/library?${new URLSearchParams({ project })}`);
  const team = () => navigateMobileHref(`/m/desktop?${new URLSearchParams({ surface: "team.roles", from: "/cockpit?v=team" })}`);
  if (compact) return <div><p>本实例{local ? ` ${local.instance_id}` : ""}：{label}{local?.preview_expired ? " · 预览已到期" : ""}</p>
    {project ? <button type="button" onClick={openProject}>{local?.state === "imported" ? "打开本实例项目" : "核对本实例项目"}</button> : null}</div>;
  return <section aria-label="当前实例接收状态">
    <h3>当前实例：{label}</h3><p>状态仅在当前私有实例 SQL 保存，不上传中心。A 实例已导入不代表 B 实例已导入。</p>
    {local ? <><p>接收实例 {local.instance_id}{local.preview_id ? ` · 原预览 ${local.preview_id}` : ""}</p>
      {shareLocalNeedsReview(local) ? <p role="alert">{shareLocalReviewMessage(local)}</p> : null}
      {local.preview_expired ? <p>本地预览已到期，不撤销既有导入。只读核对本地回执，不自动重新下载或复制。</p> : null}
      {local.result ? <><p>本地回执：{local.result.kind} / {local.result.status}{local.result.revision != null ? ` · 版本 ${local.result.revision}` : ""}</p>
        {local.result.message ? <p>{local.result.message}</p> : null}</> : null}
      {local.package_digest ? <p>本地资源包：<code>{local.package_digest}</code></p> : null}
      {project ? <button type="button" onClick={openProject}>{local.state === "imported" ? "打开本实例项目" : "核对本实例项目"}</button>
        : local.result?.kind === "team" ? <button type="button" onClick={team}>在桌面核对已有团队</button>
          : shareLocalNeedsReview(local) ? <div className="oc-mobile-next__actions">
            <button type="button" onClick={() => navigateMobileHref("/m/library")}>核对本实例项目资料</button>
            <button type="button" onClick={team}>在桌面核对我的团队</button>
          </div> : null}
    </> : <p>响应未提供本实例状态，不能推断是否已导入，请重新读取。</p>}
  </section>;
}

function MobileCommittedNotice({ failure, preview, onVerify, verifyLabel }: {
  readonly failure: SharingCommittedFailure;
  readonly preview?: Pick<ImportPreview, "id" | "digest">;
  readonly onVerify: () => void;
  readonly verifyLabel: string;
}) {
  const result = failure.result;
  return <section role="alert" aria-label="更改已经发生" className="oc-mobile-next__privacy">
    <h3>更改已经发生，回执尚未完成</h3><p>{sharingCommittedMessage(failure)}</p>
    {result?.kind === "share" ? <><p>share_id：<code>{result.share_id}</code></p><p>intent_id：<code>{result.intent_id}</code></p></> : null}
    {result?.kind === "project" || result?.kind === "team" ? <>
      {result.project_ref ? <p>既有目标：<code>{result.project_ref}</code></p> : null}
      {result.status ? <p>领域状态：{result.status}</p> : null}
      {result.status === "partial" ? <p>仅部分更改已发生；请核对已写内容和目标状态，不要当作全部完成。</p> : null}
      {result.message ? <p>{result.message}</p> : null}
      {result.draft_ids?.length ? <p>既有草案：{result.draft_ids.join("、")}</p> : null}
      {result.written ? <details open><summary>已写文件 · {result.written.length}</summary><ul>{result.written.map((path) => <li key={path}>{path}</li>)}</ul></details> : null}
    </> : null}
    {preview ? <p>原 preview_id：<code>{preview.id}</code> · digest：<code>{preview.digest}</code></p> : null}
    <p>服务器代码：<code>{failure.error}</code> · committed=true · retry_safe={String(failure.retry_safe)}</p>
    <button type="button" onClick={onVerify}>{verifyLabel}</button>
  </section>;
}

function MobileImport({ preview, local, onClose }: {
  readonly preview: ImportPreview; readonly local?: ShareLocalRecord | undefined; readonly onClose: () => void;
}) {
  const client = useQueryClient();
  const [appliedResult, setResult] = useState<ImportResult | null>(null);
  const [wasReplayed, setReplayed] = useState(false);
  const savedResult = storedImportResult(preview, local);
  const result = appliedResult || savedResult, replayed = wasReplayed || Boolean(savedResult);
  const localReview = importNeedsLocalReview(preview, local);
  const [reviewed] = useState({ id: preview.id, digest: preview.digest });
  const [committed, setCommitted] = useState<SharingCommittedFailure | null>(null);
  const invalidate = async () => { await Promise.all([sharingKeys.all, ["space"], ["operations"]].map((queryKey) => client.invalidateQueries({ queryKey }))); };
  const commit = useOperationMutation({
    mutationFn: () => {
      if (committed) throw new Error("目标已发生更改，请先核对既有目标，不能重新导入。");
      if (preview.id !== reviewed.id || preview.digest !== reviewed.digest) throw new Error("原预览已改变，不能借用另一版确认。");
      if (result || preview.kind !== "project" || !importCanCommit(preview, Date.now(), local)) throw new Error("本实例已有结果、待核对更改或预览不可用；不能再次提交。");
      return sharingApi.commitImport(reviewed);
    },
    retry: false,
    onSuccess: async (value) => { setResult(value.result); setReplayed(value.replayed === true); setCommitted(null); await invalidate(); },
    onError: async (error) => {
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
  const verify = () => {
    const ref = committed?.result?.kind === "project" ? committed.result.project_ref : undefined;
    const slug = ref?.startsWith("project://") ? ref.slice("project://".length) : preview.target_slug;
    navigateMobileHref(committed?.result?.kind === "team"
      ? `/m/desktop?${new URLSearchParams({ surface: "team.roles", from: "/cockpit?v=team" })}`
      : slug ? `/m/library?${new URLSearchParams({ project: slug })}` : "/m/library");
  };
  return <section className="oc-mobile-next__review" aria-label="导入预览">
    <h3>{committed ? "本实例导入状态核对" : result ? "本实例导入回执" : localReview ? "本实例导入状态核对" : `导入预览 · ${preview.kind === "project" ? "新项目" : "Team 包"}`}</h3>
    {savedResult ? <p role="status">正在读取本实例已有回执，当前预览只读，不会再次导入。</p> : null}
    {localReview && !result ? <p role="alert">原预览已有本实例待核对处理记录，当前只读；请先核对既有目标，不把它当作新导入。</p> : null}
    <p>来源 {preview.source_ref} · 目标 {preview.target_slug || "见领域回执"}</p>
    <ul>{preview.files.map((file) => <li key={file.path}>{file.action} · {file.path} · {file.size} B</li>)}</ul>
    <h4>依赖与冲突</h4>
    <ul>{preview.dependencies.map((dependency) => <li key={dependency.ref}>{dependency.resolved ? "已满足" : "缺失"}：{dependency.ref}</li>)}
      {preview.conflicts.map((conflict, index) => <li key={index}>{conflict}</li>)}</ul>
    <p>有效至 {preview.expires_at} · <code>{preview.digest}</code></p>
    <p>不会运行技能、连接工具或安装插件。Project 导入为新项目，不静默覆盖同名内容。</p>
    {committed ? <MobileCommittedNotice failure={committed} preview={reviewed} onVerify={verify} verifyLabel="核对既有导入目标" />
      : preview.kind === "team" ? <p>轻量端可核对 Team 资源包；采纳和团队治理请在桌面客户端继续。</p>
      : result ? <><p role={result.status === "partial" ? "alert" : "status"}>服务器回执：{result.status} · {result.message}</p>
        {replayed ? <p>同一预览的回执，没有再次导入。</p> : null}
        {result.status === "partial" ? <p role="alert">只完成了部分导入，目标项目保持暂停；不当作全部成功。请核对服务器原因与已写文件，在桌面处理。</p> : null}
        {result.written ? <details open><summary>已写文件 · {result.written.length}</summary><ul>{result.written.map((path) => <li key={path}>{path}</li>)}</ul></details> : null}
        {result.project_ref?.startsWith("project://") ? <button onClick={() => navigateMobileHref(`/m/library?${new URLSearchParams({ project: result.project_ref!.slice("project://".length) })}`)}>查看导入资料</button> : null}</>
        : <button type="button" disabled={commit.isPending || !importCanCommit(preview, Date.now(), local)} onClick={() => commit.mutate()}>确认按此预览导入新项目</button>}
    {commit.isError && !sharingCommittedFailure(commit.error) ? <p role="alert">{sharingFailure(commit.error)} 请先核对目标结果，不会自动重试。</p> : null}
    {!committed ? <button type="button" disabled={commit.isPending} onClick={onClose}>关闭本地预览</button> : null}
  </section>;
}

function MobileDraftEditor({ draft, status, filePath }: { readonly draft: DraftRecord; readonly status: SharingStatus | undefined; readonly filePath: string }) {
  const client = useQueryClient();
  const source = useQuery(sharingQueries.sourceVersion(draft.source_ref));
  const sentShare = useQuery({
    ...sharingQueries.item(draft.share_id || ""), enabled: draft.status === "sent" && Boolean(draft.share_id),
  });
  const packageDownload = useDraftPackageDownload(draft);
  const { subject, body, to, setSubject, setBody, setTo, recipients, dirty, stale, expectedRevision, adopt, discard } = useDraftForm(draft);
  const [review, setReview] = useState<SendReview | null>(null), [consent, setConsent] = useState(false);
  const [confirm, setConfirm] = useState<"refresh" | "delete" | null>(null);
  const [notice, setNotice] = useState("");
  const [fileDirty, setFileDirty] = useState(false);
  const [sendOutcome, setSendOutcome] = useState<SharingCommittedFailure | null>(null);
  useEffect(() => { setReview(null); setConsent(false); }, [draft.revision]);
  const editable = (draft.status === "draft" || draft.status === "failed") && !sendOutcome;
  const stateLabel = sendOutcome ? sendOutcome.result?.kind === "share" ? "中心已接受，回执待核对" : "更改已发生，回执待核对" : DRAFT_STATUS_LABEL[draft.status];
  const invalid = status ? draftValidation(subject, body, recipients, status.limits) : "";
  const update = useOperationMutation({
    mutationFn: (refresh: boolean) => sharingApi.updateDraft({ draft_id: draft.id, expected_revision: expectedRevision,
      ...(refresh ? { refresh_attachment: true } : { subject, body, recipients }) }),
    retry: false,
    onSuccess: async (value) => {
      adopt(value.draft);
      client.setQueryData(sharingKeys.draft(draft.id), value);
      setReview(null); setConsent(false); setConfirm(null);
      await client.invalidateQueries({ queryKey: sharingKeys.all });
    },
  });
  const send = useOperationMutation({
    mutationFn: async (_input: void, operation) => {
      if (sendOutcome) throw new Error("官方已报告更改发生，请先核对既有发送记录，不能再次发送。");
      if (!review || !consent || dirty || stale || fileDirty) throw new Error("请保存并核对当前版本。");
      const request = reviewedSendRequest(draft, review);
      const current = await sharingApi.status();
      if (!current.can_send) throw new Error(current.reason || "当前账号不可发送。");
      return operation.run(() => sharingApi.sendDraft(request));
    },
    retry: false,
    onSuccess: (value) => { adopt(value.draft); client.setQueryData(sharingKeys.draft(draft.id), value); setReview(null); setConsent(false); setSendOutcome(null); },
    onError: (error) => {
      setReview(null); setConsent(false);
      const outcome = sharingCommittedFailure(error);
      if (outcome) setSendOutcome(outcome);
    },
    onSettled: async () => { await client.invalidateQueries({ queryKey: sharingKeys.all }); },
  });
  const resetSend = send.reset;
  useEffect(() => {
    const outcome = sendOutcome?.result;
    if (outcome?.kind === "share" && draft.status === "sent" && draft.share_id === outcome.share_id && draft.send_intent_id === outcome.intent_id) {
      setSendOutcome(null); resetSend(); setNotice("已核对同一 share_id / intent_id 的发送回执。");
    }
  }, [draft.status, draft.share_id, draft.send_intent_id, sendOutcome, resetSend]);
  const remove = useOperationMutation({
    mutationFn: () => sharingApi.deleteDraft(draft.id, expectedRevision), retry: false,
    onSuccess: async () => { await client.invalidateQueries({ queryKey: sharingKeys.all }); navigateMobileHref(mobileUserHref("sent")); },
  });
  const busy = update.isPending || send.isPending || remove.isPending || packageDownload.busy;
  return <>
    <button type="button" onClick={() => navigateMobileHref(mobileUserHref("sent"))}>← 发件箱</button>
    <h2>{draft.source_title} · {stateLabel}</h2><p>revision {draft.revision} · <code>{draft.source_ref}</code></p>
    {source.data && draft.attachments.some((attachment) => attachment.source_revision !== source.data) ? <p role="status">来源已有更新（版本 {source.data}），附件仍保持原快照；主动更新后必须重新核对。</p> : null}
    {source.isError ? <p role="alert">来源版本读取失败：{sharingFailure(source.error)}</p> : null}
    {draft.error ? <p role="alert">{draft.error}</p> : null}
    {stale ? <p role="alert">服务器已更新到 revision {draft.revision}；未保存修改仍基于 {expectedRevision}，不会自动覆盖 Agent 的新版本。请核对并放弃本地修改后载入。</p> : null}
    {!sendOutcome && (draft.status === "unknown" || draft.status === "sending") ? <p role="status">可能已经发送，请先重新读取；只能查询 / 重试此草稿已有的发送意图，不要创建新草稿重复发送。</p> : null}
    {draft.status === "sent" && draft.share_id ? <>
      {sentShare.isPending ? <p role="status">正在读取已发送记录的官网链接…</p> : null}
      {sentShare.isError ? <p role="alert">分享链接读取失败：{sharingFailure(sentShare.error)} <button type="button" onClick={() => void sentShare.refetch()}>重新读取分享链接</button></p> : null}
      {sentShare.data && !sentShare.isError ? <ShareLinkControl id={sentShare.data.item.id} url={sentShare.data.item.share_url} /> : null}
    </> : null}
    <form onSubmit={(event) => { event.preventDefault(); if (!invalid && editable && !stale && !fileDirty) update.mutate(false); }}>
      <label>收件 OC 账号 ID（每行一个，不是邮箱）<textarea rows={2} value={to} disabled={busy || fileDirty || !editable} onChange={(event) => { setTo(event.target.value); setReview(null); }} /></label>
      <label>主题<input required value={subject} disabled={busy || fileDirty || !editable} onChange={(event) => { setSubject(event.target.value); setReview(null); }} /></label>
      <label>正文<textarea rows={7} value={body} disabled={busy || fileDirty || !editable} onChange={(event) => { setBody(event.target.value); setReview(null); }} /></label>
      {invalid ? <p role="alert">{invalid}</p> : null}
      <button type="submit" disabled={busy || fileDirty || stale || !editable || !dirty || Boolean(invalid)}>保存这一版草稿</button>
      <button type="button" disabled={busy || fileDirty || (!dirty && !stale)} onClick={discard}>放弃未保存修改并载入服务器版本</button>
      <button type="button" disabled={busy || fileDirty} onClick={() => { setReview(null); setConsent(false); void client.invalidateQueries({ queryKey: sharingKeys.draft(draft.id) }); }}>重新读取版本</button>
    </form>
    <section><h3>固定附件范围</h3><p>来源更新不会自动替换附件；主动更新会增加 revision 并使原确认失效。</p>
      <button type="button" disabled={busy || fileDirty || dirty || stale} onClick={() => void packageDownload.download()}>
        {packageDownload.busy ? "正在读取本地附件包…" : "下载附件包复核"}</button>
      <p>只下载本地不可变 ZIP，供完整检查二进制 / 大文件；不上传官方，不修改源对象。</p>
      {packageDownload.message ? <p role="status">{packageDownload.message}</p> : null}
      {packageDownload.error ? <p role="alert">{packageDownload.error}</p> : null}
      {draft.attachments.map((attachment, index) => <details key={index}><summary>{attachment.name} · {attachment.size} B · {attachment.file_count} 个文件</summary>
        <p>来源版本 {attachment.source_revision}</p><p><code>{attachment.digest}</code></p>
        <ul>{attachment.files.map((file) => <li key={file.path}>{file.path} · {file.size} B<small>{file.sha256}</small>
          <button type="button" disabled={busy || fileDirty} onClick={() => {
            setReview(null); setConsent(false); navigateMobileHref(mobileUserHref("sent", { draft: draft.id, draft_path: file.path }));
          }}>预览 / 编辑 {file.path}</button></li>)}</ul>
        {attachment.draft_edits?.length ? <p>草稿独立修改：{attachment.draft_edits.join("、")}</p> : null}</details>)}
      <p>清单不等于已扫描敏感信息；请检查凭据、个人信息和无关内容。</p>
      <button type="button" disabled={busy || fileDirty || stale || !editable || dirty} onClick={() => setConfirm("refresh")}>主动更新附件</button>
      <button type="button" disabled={busy || fileDirty || stale || !editable} onClick={() => setConfirm("delete")}>删除本地草稿</button>
      {confirm ? <section aria-label="确认草稿操作"><p>{confirm === "refresh" ? "确认按原范围重新读取来源并替换快照（包括草稿内独立修改）？revision 增加，必须重新核对。" : "确认不可恢复地删除这份本地草稿？不撤回已发送内容。"}</p>
        <button type="button" disabled={busy} onClick={() => confirm === "refresh" ? update.mutate(true) : remove.mutate()}>确认{confirm === "refresh" ? "更新" : "删除"}</button>
        <button type="button" disabled={busy} onClick={() => setConfirm(null)}>取消</button></section> : null}
    </section>
    {filePath ? <MobileDraftFile key={`${filePath}:${draft.revision}`} draft={draft} path={filePath} editable={editable && !dirty && !stale && !busy}
      onDirty={setFileDirty} onClose={() => { navigateMobileHref(mobileUserHref("sent", { draft: draft.id })); setFileDirty(false); }} onSaved={(value) => {
        adopt(value); client.setQueryData(sharingKeys.draft(draft.id), { draft: value }); navigateMobileHref(mobileUserHref("sent", { draft: draft.id })); setFileDirty(false); setReview(null); setConsent(false);
        setNotice("草稿附件已保存，源对象未修改；revision 与包摘要已更新，必须重新核对发送。");
        void client.invalidateQueries({ queryKey: sharingKeys.all });
      }} /> : null}
    <button type="button" disabled={busy || fileDirty || stale || !editable || dirty} onClick={() => {
      void getPlatformBridge().copyText(draftAgentTask(draft, "请完善这份分享的主题和说明，保持已选资源范围不变。"))
        .then(() => setNotice("已复制资源 ref、revision 和修改任务，没有发送。"), (error: unknown) => setNotice(sharingFailure(error)));
    }}>复制给 Agent 修改（不发送）</button>
    <section aria-label="人工发送"><h3>人工发送</h3>
      <p>亲自确认才上传本次正文、收件人与附件到官方。服务端存储保护不等于端到端加密；撤回或到期不能删除别人已下载、导入、复制的内容。</p>
      {!status?.can_send && !sendOutcome ? <p role="status">不能发送：{status?.reason || "尚未确认分享身份"}。仍可本地保存草稿。</p> : null}
      {sendOutcome ? <MobileCommittedNotice failure={sendOutcome} verifyLabel="核对既有发送记录" onVerify={() => {
        navigateMobileHref(mobileUserHref("sent", sendOutcome.result?.kind === "share" ? { share: sendOutcome.result.share_id } : {}));
      }} /> : null}
      {fileDirty ? <p role="status">附件还有未保存修改，不能发送旧快照冒充新内容。</p> : null}
      {!review ? <button type="button" disabled={busy || Boolean(sendOutcome) || fileDirty || stale || dirty || !status?.can_send || !draft.recipients.length || Boolean(invalid)
        || !["draft", "failed", "unknown"].includes(draft.status)} onClick={() => {
        try { setReview({ revision: draft.revision, digest: attachmentDigest(draft) }); setConsent(false); }
        catch (error) { setNotice(sharingFailure(error)); }
      }}>核对上传版本…</button> : <section aria-label="发送前核对">
        <p>发给 {draft.recipients.join("、")} · {draft.subject}</p><pre>{draft.body}</pre>
        <p>revision {review.revision} · <code>{review.digest}</code> · 有效期 7 天</p>
        <label><input type="checkbox" checked={consent} disabled={busy} onChange={(event) => setConsent(event.target.checked)} />我已核对上方文件范围、版本、正文、收件人和隐私，同意上传。</label>
        <button type="button" disabled={busy || !consent} onClick={() => send.mutate()}>亲自确认发送这一版</button>
        <button type="button" disabled={busy} onClick={() => { setReview(null); setConsent(false); }}>取消发送</button></section>}
    </section>
    {notice ? <p role="status">{notice}</p> : null}
    {[update, remove].map((mutation, index) => mutation.isError ? <p key={index} role="alert">{sharingFailure(mutation.error)} 请重新读取并核对结果。</p> : null)}
    {send.isError && !sendOutcome ? <p role="alert">{sharingFailure(send.error)} 请先核对既有发送状态，不会自动重试。</p> : null}
  </>;
}

function MobileDraft({ id, status, filePath }: { readonly id: string; readonly status: SharingStatus | undefined; readonly filePath: string }) {
  const read = useQuery(sharingQueries.draft(id));
  return <>{read.isPending ? <p role="status">正在读取本实例草稿…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button onClick={() => void read.refetch()}>重新读取</button></p> : null}
    {read.data ? <MobileDraftEditor key={id} draft={read.data.draft} status={status} filePath={filePath} /> : null}</>;
}

function MobileShareItem({ id, folder, importRequested, instanceId }: {
  readonly id: string; readonly folder: MailboxFolder; readonly importRequested: boolean; readonly instanceId: string | null | undefined;
}) {
  const read = useQuery(sharingQueries.item(id));
  const item = read.data?.item;
  const flow = useShareImportPreview(item, importRequested && !read.isError && !read.isFetching), preview = flow.preview;
  const clientHref = shareClientHref(instanceId, id, window.location.origin);
  return <><button onClick={() => navigateMobileHref(mobileUserHref(folder))}>← {folder === "inbox" ? "收件箱" : "发件箱"}</button>
    {read.isPending ? <p role="status">正在读取分享…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button onClick={() => void read.refetch()}>重新读取</button></p> : null}
    {item ? <><h2>{item.subject}</h2><p>来自 {item.sender_account_id} · 来源实例 {item.source_instance_id}</p><p>收件人 {item.recipients.join("、")}</p>
      <pre>{item.body}</pre><p>附件 {item.package_size} B · <code>{item.package_digest}</code></p><p>到期 {item.expires_at}</p>
      <ShareLinkControl id={item.id} url={item.share_url} />
      {importRequested ? <p role="status">分享导入接入：仅准备本地预览，仍须你确认后才会导入。</p> : null}
      <MobileLocalStatus local={item.local} />
      <button type="button" disabled={read.isFetching || flow.busy} onClick={() => void read.refetch()}>重新读取当前实例状态</button>
      {item.revoked_at || Date.parse(item.expires_at) <= Date.now() ? <p role="alert">已撤回或过期，不能再下载；已下载的副本不会被删除。</p>
        : !flow.copying ? <>
          <button type="button" disabled={flow.busy || preview !== null || !flow.defaultAllowed} onClick={flow.prepareDefault}>
            {flow.readExisting ? "查看本地预览 / 既有回执" : flow.needsRenew ? "重新预览原目标（不新复制）" : "下载到本实例并预览"}</button>
          {flow.canCopy ? <button type="button" disabled={flow.busy} onClick={flow.beginCopy}>明确复制到另一项目…</button> : null}
        </> : <section aria-label="明确新复制"><h3>复制为另一份项目</h3>
          <p>旧目标 {flow.existingSlug || "未在回执中提供"} 保留；只有明确不同 target_slug 才请求新复制。</p>
          <label>另一份项目的目标标识<input required value={flow.target} disabled={flow.busy || preview !== null} onChange={(event) => flow.setTarget(event.target.value)} /></label>
          {flow.sameCopyTarget ? <p role="alert">目标与本实例已有标识相同，请读取既有回执。</p> : null}
          <button type="button" disabled={flow.busy || preview !== null || !flow.target.trim() || flow.sameCopyTarget}
            onClick={() => flow.prepare.mutate(true)}>预览另一份项目复制</button>
          <button type="button" disabled={flow.busy} onClick={flow.cancelCopy}>取消新复制</button>
        </section>}
      {flow.restored.isFetching ? <p role="status">正在读取本实例原预览，不重下载资源包…</p> : null}
      {flow.restored.isError && !flow.copying ? <p role="alert">本地预览读取失败：{sharingFailure(flow.restored.error)}
        <button type="button" onClick={flow.restore}>重新读取原预览</button></p> : null}
      {flow.prepare.isError ? <p role="alert">{sharingFailure(flow.prepare.error)}</p> : null}
      {preview ? <MobileImport key={preview.id} preview={preview} local={flow.copying ? undefined : item.local} onClose={flow.close} /> : null}
      {importRequested || preview?.kind === "team" ? <p>{clientHref
        ? <a href={clientHref}>在客户端继续这份分享</a>
        : "当前实例未提供可用的客户端接入标识或地址；请先在客户端连接此实例，再从用户中心收件箱打开分享。"}</p> : null}
    </> : null}</>;
}

function MobileMail({ folder, enabled }: { readonly folder: MailboxFolder; readonly enabled: boolean }) {
  const mail = useInfiniteQuery({ ...sharingQueries.mailbox(folder), enabled });
  const drafts = useQuery({ ...sharingQueries.drafts(), enabled: folder === "sent" });
  const items = [...new Map(mail.data?.pages.flatMap((page) => page.items).map((item) => [item.id, item]) ?? []).values()];
  return <>
    {folder === "sent" ? <section><h2>本实例草稿</h2>
      {drafts.isPending ? <p role="status">正在读取草稿…</p> : null}
      {drafts.isError ? <p role="alert">{sharingFailure(drafts.error)} <button onClick={() => void drafts.refetch()}>重新读取</button></p> : null}
      {!drafts.isPending && !drafts.isError && !drafts.data?.drafts.length ? <p>没有草稿，可在「资料」打开项目后生成。其他实例的草稿不会同步到这里。</p> : null}
      <div className="oc-mobile-next__list">{drafts.data?.drafts.map((draft) => <article key={draft.id}><h3>{draft.subject || draft.source_title}</h3>
        <p>{DRAFT_STATUS_LABEL[draft.status]} · revision {draft.revision}</p><button onClick={() => navigateMobileHref(mobileUserHref("sent", { draft: draft.id }))}>核对草稿</button></article>)}</div>
    </section> : null}
    <section><h2>{folder === "inbox" ? "收到的分享" : "官方已发送记录"}</h2>
      {!enabled ? <p role="status">官方收发索引未配置或身份尚未验证；不把本地草稿当作已发送。</p> : null}
      {mail.isPending && enabled ? <p role="status">正在读取分享索引…</p> : null}
      {mail.isError ? <p role="alert">{sharingFailure(mail.error)}</p> : null}
      <button disabled={!enabled || mail.isFetching} onClick={() => void mail.refetch()}>重新读取索引</button>
      {!mail.isPending && !mail.isError && !items.length ? <p>当前没有分享记录。</p> : null}
      <div className="oc-mobile-next__list">{items.map((item) => <article key={item.id}><h3>{item.subject}</h3><p>{item.created_at} · 来源实例 {item.source_instance_id}</p>
        <MobileLocalStatus local={item.local} compact />
        <button onClick={() => navigateMobileHref(mobileUserHref(folder, { share: item.id }))}>阅读分享</button></article>)}</div>
      {mail.hasNextPage ? <button disabled={mail.isFetchingNextPage || !enabled} onClick={() => void mail.fetchNextPage()}>加载更多</button> : null}
    </section>
  </>;
}

function MobileAccount({ bindings }: { readonly bindings: boolean }) {
  const self = useQuery(accountCenterQueries.self()), credentials = useQuery({ ...accountCenterQueries.credentials(), enabled: bindings });
  const client = useQueryClient(), server = useQuery(serverInfoQueries.get());
  const origin = safeOrigin(server.data?.official_origin);
  const [selected, setSelected] = useState<AccountCredential | null>(null);
  const revoke = useOperationMutation({ mutationFn: (row: AccountCredential) => accountCenterApi.revoke(row), retry: false,
    onSuccess: async (value) => { if (!value.ok) throw new Error("服务器未确认撤销。"); setSelected(null); await client.invalidateQueries({ queryKey: accountCenterKeys.all }); } });
  return <>
    <p>当前实例成员与官方分享账号分开验证，不按邮箱或同名账号猜测绑定。</p>
    {self.isPending ? <p role="status">正在读取当前成员身份…</p> : null}
    {self.isError ? <p role="alert">{sharingFailure(self.error)} <button onClick={() => void self.refetch()}>重新读取</button></p> : null}
    {self.data ? <dl><dt>实例成员</dt><dd>{self.data.account.id} · {self.data.identity?.display_name || self.data.account.display_name}</dd>
      <dt>登录邮箱</dt><dd>{self.data.identity?.email || "本次会话未提供"}</dd><dt>实例角色</dt><dd>{self.data.account.tenant_role || self.data.account.role}</dd></dl> : null}
    {server.isPending ? <p role="status">正在读取官方站点地址…</p> : origin ? <a href={`${origin}/account`} target="_blank" rel="noopener noreferrer">在官方站点管理 OC 账号 ↗</a>
      : !server.isError ? <p>此实例未公布官方账号站点地址。</p> : null}
    {server.isError ? <p role="alert">{sharingFailure(server.error)}</p> : null}
    {bindings ? <section><h2>设备与应用授权</h2><p>此处只列仓库已支持的授权；不声称具备任意第三方账号连接。供应商和工具凭据仍由 Agent 自管。</p>
      {credentials.isPending ? <p role="status">正在读取授权…</p> : null}
      {credentials.isError ? <p role="alert">{sharingFailure(credentials.error)} <button onClick={() => void credentials.refetch()}>重新读取</button></p> : null}
      {!credentials.isPending && !credentials.isError && !revocableAccountCredentials(credentials.data?.hands ?? []).length ? <p>没有有效的可撤销授权记录。浏览器 Cookie 会话从页面右上角退出。</p> : null}
      {revocableAccountCredentials(credentials.data?.hands ?? []).map((row) => <article key={`${row.kind}:${row.label}`}><h3>{row.label}</h3><p>{row.kind} · {row.engine} · 到期 {row.expires_at || "未设置"}</p>
        <button disabled={revoke.isPending} onClick={() => setSelected(row)}>撤销此授权</button></article>)}
      {selected ? <section aria-label="确认撤销授权"><p>撤销「{selected.label}」后该设备或应用必须重新授权；不删除数据和其他设备授权。</p>
        <button disabled={revoke.isPending} onClick={() => revoke.mutate(selected)}>确认撤销</button><button disabled={revoke.isPending} onClick={() => setSelected(null)}>取消</button></section> : null}
      {revoke.isError ? <p role="alert">{sharingFailure(revoke.error)}</p> : null}
    </section> : null}
  </>;
}

export function MobileUserSurface() {
  const location = useMobileLocation(), params = new URL(location, window.location.origin).searchParams;
  const view = ["inbox", "sent", "account", "bindings"].includes(params.get("view") || "") ? params.get("view")! : "inbox";
  const status = useQuery(sharingQueries.status());
  const draft = view === "sent" ? params.get("draft") : null, share = params.get("share");
  const importing = params.get("share_intent") === "import";
  const expectedInstance = importing ? params.get("share_instance") : null;
  const targetReady = !expectedInstance || status.data?.instance_id === expectedInstance;
  return <section className="oc-mobile-next__surface" aria-label="用户中心">
    <header className="oc-mobile-next__heading"><h1>用户中心</h1><p>人与人分享的资源包，不是自动化中的 Agent 工作消息。</p></header>
    <nav className="oc-mobile-next__actions" aria-label="用户中心栏目">{[["inbox", "收件箱"], ["sent", "发件箱"], ["account", "账号信息"], ["bindings", "账号绑定"]].map(([key, title]) =>
      <button type="button" key={key} aria-current={view === key ? "page" : undefined} onClick={() => navigateMobileHref(mobileUserHref(key))}>{title}</button>)}</nav>
    {status.isPending ? <p role="status">正在确认分享身份…</p> : null}
    {status.isError ? <p role="alert">{sharingFailure(status.error)} <button onClick={() => void status.refetch()}>重新读取分享状态</button></p> : null}
    {status.data ? <section className="oc-mobile-next__privacy"><p>当前实例：{status.data.instance_id || "未提供标识"}。本地草稿不跨实例同步，只有明确发送才上传官方。</p>
      <p>官方分享账号：{status.data.account ? `${status.data.account.display_name || status.data.account.email} (${status.data.account.id})` : "未安全绑定"}</p>
      <p>资源包上限 {status.data.limits.package_bytes} B，正文 {status.data.limits.body_bytes} B，最多 {status.data.limits.recipients} 个收件账号。</p>
      {!status.data.can_send ? <p>发送不可用：{status.data.reason || "服务端未给出原因"}</p> : null}</section> : null}
    {view === "account" || view === "bindings" ? <MobileAccount bindings={view === "bindings"} />
      : draft ? <MobileDraft key={draft} id={draft} status={status.data} filePath={params.get("draft_path") || ""} />
        : share ? targetReady
          ? <MobileShareItem key={share} id={share} folder={view === "sent" ? "sent" : "inbox"} importRequested={importing && status.data?.enabled === true} instanceId={status.data?.instance_id} />
          : <p role={status.data ? "alert" : "status"}>{status.data
            ? status.data.instance_id === null ? `分享身份尚未就绪：${status.data.reason || "请先完成账号和分享配置"} 未启动导入。`
              : "当前实例不是链接所选目标，没有读取或导入这份分享。请回官网重新选择。"
            : "正在核对分享目标 OC…"}</p>
          : <MobileMail folder={view === "sent" ? "sent" : "inbox"} enabled={status.data?.enabled === true && status.data.account !== null} />}
  </section>;
}
