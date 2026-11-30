import { useEffect, useState } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { DraftRecord, MailboxFolder, SharingCommittedFailure, SharingStatus } from "@oc/contract/sharing";
import { getPlatformBridge } from "@/platform/runtime";
import { useOperationMutation } from "@/query/operation-mutation";
import { sharingApi } from "@/query/sharing.api";
import { sharingKeys, sharingQueries } from "@/query/sharing.queries";
import {
  attachmentDigest, draftAgentTask, draftValidation, DRAFT_STATUS_LABEL,
  reviewedSendRequest, shareDraftHref, sharingCommittedFailure, sharingFailure, type SendReview,
} from "@/query/sharing-model";
import { Dialog } from "@/ui/primitives";
import { AccountBindings, AccountInformation } from "./account-information";
import { AttachmentScope, ByteSize, CommittedSharingNotice, ImportReview, ShareLocalStatus, SharingAvailability } from "./sharing-components";
import { DraftFileEditor } from "./draft-file-editor";
import { useDraftForm } from "@/state/sharing/useDraftForm";
import { useDraftPackageDownload } from "@/state/sharing/useDraftPackageDownload";
import { useShareImportPreview } from "@/state/sharing/useShareImportPreview";
import { ShareLinkControl } from "@/ui/sharing-link";
import "./user-center.css";

function userHref(folder: MailboxFolder, share?: string): string {
  return `/cockpit?${new URLSearchParams({ v: "user", ...(folder === "sent" ? { user_view: "sent" } : {}), ...(share ? { share } : {}) })}`;
}

function Mailbox({ folder, enabled, onNavigate }: { readonly folder: MailboxFolder; readonly enabled: boolean; readonly onNavigate: (href: string) => void }) {
  const mailbox = useInfiniteQuery({ ...sharingQueries.mailbox(folder), enabled });
  const items = [...new Map(mailbox.data?.pages.flatMap((page) => page.items).map((item) => [item.id, item]) ?? []).values()];
  if (!enabled && !mailbox.data) return <p>还没有连上官方分享服务。登录并验证账号后，这里会显示往来的分享；这台 OC 上的草稿不受影响。</p>;
  return <section aria-label={folder === "inbox" ? "收到的分享" : "已发送的分享"}>
    <div className="oc-region-bar"><strong>{folder === "inbox" ? "收到的分享" : "已发送的分享"}</strong>
      <button type="button" disabled={!enabled || mailbox.isFetching} onClick={() => void mailbox.refetch()}>重新读取</button></div>
    {mailbox.isPending ? <p role="status">正在读取分享…</p> : null}
    {mailbox.isError ? <p role="alert">{sharingFailure(mailbox.error)} 下面显示的可能不是最新结果。</p> : null}
    {!mailbox.isPending && !mailbox.isError && !items.length ? <p>还没有{folder === "inbox" ? "收到" : "发送"}分享。</p> : null}
    <ul className="oc-sharing-list">{items.map((item) => <li key={item.id}>
      <button type="button" onClick={() => onNavigate(userHref(folder, item.id))}><strong>{item.subject || "无主题"}</strong>
        <span>{folder === "inbox" ? `来自 ${item.sender_account_id}` : `发给 ${item.recipients.join("、")}`}</span>
        <small>{item.created_at} · {item.revoked_at ? "已撤回" : Date.parse(item.expires_at) <= Date.now() ? "已过期" : "可查看"}</small></button>
      <ShareLocalStatus local={item.local} compact onNavigate={onNavigate} />
    </li>)}</ul>
    {mailbox.hasNextPage ? <button type="button" disabled={mailbox.isFetchingNextPage || !enabled} onClick={() => void mailbox.fetchNextPage()}>
      {mailbox.isFetchingNextPage ? "正在读取…" : "加载更多"}</button> : null}
  </section>;
}

function DraftList({ onNavigate }: { readonly onNavigate: (href: string) => void }) {
  const drafts = useQuery(sharingQueries.drafts());
  const [filter, setFilter] = useState("");
  const rows = drafts.data?.drafts.filter((draft) => !filter || draft.status === filter) ?? [];
  return <section aria-label="草稿">
    <div className="oc-region-bar"><strong>草稿</strong><label>状态 <select value={filter} onChange={(event) => setFilter(event.target.value)}>
      <option value="">全部</option>{Object.entries(DRAFT_STATUS_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <button type="button" disabled={drafts.isFetching} onClick={() => void drafts.refetch()}>重新读取</button></div>
    {drafts.isPending ? <p role="status">正在读取草稿…</p> : null}
    {drafts.isError ? <p role="alert">{sharingFailure(drafts.error)} 草稿没有读出来，不代表没有草稿。</p> : null}
    {!drafts.isPending && !drafts.isError && !rows.length ? <p>这里还没有草稿。到项目或团队里选中要分享的内容，点「生成分享草稿」开始。</p> : null}
    <ul className="oc-sharing-list">{rows.map((draft) => <li key={draft.id}><button type="button" onClick={() => onNavigate(shareDraftHref(draft.id))}>
      <strong>{draft.subject || draft.source_title}</strong><span>{DRAFT_STATUS_LABEL[draft.status]} · 第 {draft.revision} 版 · {draft.source_title}</span>
      <small>{draft.updated_at} · {draft.recipients.length ? draft.recipients.join("、") : "未填写收件人"}</small>
      {draft.error ? <span role="alert">{draft.error}</span> : null}
    </button></li>)}</ul>
  </section>;
}

function DraftEditor({ draft, status, onNavigate, filePath }: {
  readonly draft: DraftRecord; readonly status: SharingStatus | undefined; readonly onNavigate: (href: string) => void; readonly filePath: string;
}) {
  const client = useQueryClient();
  const source = useQuery(sharingQueries.sourceVersion(draft.source_ref));
  const sentShare = useQuery({
    ...sharingQueries.item(draft.share_id || ""), enabled: draft.status === "sent" && Boolean(draft.share_id),
  });
  const packageDownload = useDraftPackageDownload(draft);
  const { subject, body, to, setSubject, setBody, setTo, recipients, dirty, stale, expectedRevision, adopt, discard } = useDraftForm(draft);
  const [task, setTask] = useState("请完善这份分享的主题和说明，保持已选资源范围不变。");
  const [notice, setNotice] = useState("");
  const [review, setReview] = useState<SendReview | null>(null);
  const [consent, setConsent] = useState(false);
  const [expires, setExpires] = useState(7);
  const [confirm, setConfirm] = useState<"delete" | "refresh" | null>(null);
  const [fileDirty, setFileDirty] = useState(false);
  const [sendOutcome, setSendOutcome] = useState<SharingCommittedFailure | null>(null);
  useEffect(() => { setReview(null); setConsent(false); }, [draft.revision]);
  const editable = (draft.status === "draft" || draft.status === "failed") && !sendOutcome;
  const stateLabel = sendOutcome ? sendOutcome.result?.kind === "share" ? "已发出，结果待确认" : "已有改动，结果待确认" : DRAFT_STATUS_LABEL[draft.status];
  const invalid = status ? draftValidation(subject, body, recipients, status.limits) : "";
  const refresh = async (value?: DraftRecord) => {
    if (value) { adopt(value); client.setQueryData(sharingKeys.draft(draft.id), { draft: value }); }
    await client.invalidateQueries({ queryKey: sharingKeys.all });
  };
  const update = useOperationMutation({
    mutationFn: (refreshAttachment: boolean) => sharingApi.updateDraft({
      draft_id: draft.id, expected_revision: expectedRevision,
      ...(refreshAttachment ? { refresh_attachment: true } : { subject, body, recipients }),
    }),
    retry: false,
    onSuccess: async (value) => { setConfirm(null); setReview(null); setConsent(false); setNotice("这一版草稿已保存。发送前请再核对一遍内容。"); await refresh(value.draft); },
    onError: () => { setReview(null); setConsent(false); },
  });
  const send = useOperationMutation({
    mutationFn: async (_input: void, operation) => {
      if (sendOutcome) throw new Error("这份分享可能已经发出，请先到「已发送的分享」里确认，不要再发一次。");
      if (!review || !consent || dirty || stale || fileDirty) throw new Error("请先保存修改，再核对这一版内容。");
      const request = reviewedSendRequest(draft, review, expires);
      const current = await sharingApi.status();
      if (!current.can_send) throw new Error(current.reason || "当前账号不能发送。");
      return operation.run(() => sharingApi.sendDraft(request));
    },
    retry: false,
    onSuccess: async (value) => {
      setReview(null); setConsent(false); setSendOutcome(null);
      setNotice(`当前状态：${DRAFT_STATUS_LABEL[value.draft.status]}。${value.replayed ? "这是同一次发送的结果，没有发出第二份。" : ""}`);
      await refresh(value.draft);
    },
    onError: (error) => {
      setReview(null); setConsent(false);
      const outcome = sharingCommittedFailure(error);
      if (outcome) setSendOutcome(outcome);
    },
    onSettled: async () => { await refresh(); },
  });
  const resetSend = send.reset;
  useEffect(() => {
    const outcome = sendOutcome?.result;
    if (outcome?.kind === "share" && draft.status === "sent" && draft.share_id === outcome.share_id && draft.send_intent_id === outcome.intent_id) {
      setSendOutcome(null); resetSend(); setNotice("已确认：这份分享发出了一次。");
    }
  }, [draft.status, draft.share_id, draft.send_intent_id, sendOutcome, resetSend]);
  const remove = useOperationMutation({
    mutationFn: () => sharingApi.deleteDraft(draft.id, expectedRevision),
    retry: false,
    onSuccess: async () => { await refresh(); onNavigate(userHref("sent")); },
  });
  const busy = update.isPending || send.isPending || remove.isPending || packageDownload.busy;
  const beginReview = () => {
    setNotice("");
    try { setReview({ revision: draft.revision, digest: attachmentDigest(draft) }); setConsent(false); }
    catch (error) { setNotice(sharingFailure(error)); }
  };
  return <article className="oc-account-object">
    <div className="oc-region-bar"><button type="button" onClick={() => onNavigate(userHref("sent"))}>← 发件箱</button>
      <strong>{stateLabel} · 第 {draft.revision} 版</strong>
      <button type="button" disabled={busy || fileDirty} onClick={() => void client.invalidateQueries({ queryKey: sharingKeys.draft(draft.id) })}>重新读取</button></div>
    <h1 tabIndex={-1} data-restoration-key="surface-title">{draft.source_title}的分享草稿</h1>
    <p>附件是生成草稿那一刻的内容。之后「{draft.source_title}」再有改动，附件不会跟着变；
      想发新内容，请点「更新附件到最新」再核对一遍。</p>
    {source.data && draft.attachments.some((attachment) => attachment.source_revision !== source.data)
      ? <p role="status">「{draft.source_title}」在生成草稿后又有改动。附件还是当时的内容；要发送新内容，请先更新附件再核对。</p> : null}
    {source.isError ? <p role="alert">没能确认来源现在是否有改动：{sharingFailure(source.error)} 附件保持不变。</p> : null}
    {draft.error ? <p role="alert">上次没有成功：{draft.error}</p> : null}
    {stale ? <p role="alert">这份草稿刚被改到第 {draft.revision} 版，而你正在改的是第 {expectedRevision} 版。
      你的修改不会覆盖新版本；请先看一眼新版本，再放弃这里未保存的修改并载入它。</p> : null}
    {!sendOutcome && (draft.status === "unknown" || draft.status === "sending") ? <p role="status">这次发送可能已经发出。请先重新读取结果，不要另建草稿再发；需要重试时，在这份草稿上重试即可，不会发出第二份。</p> : null}
    {draft.status === "sent" && draft.share_id ? <>
      {sentShare.isPending ? <p role="status">正在读取分享链接…</p> : null}
      {sentShare.isError ? <p role="alert">分享链接读取失败：{sharingFailure(sentShare.error)} <button type="button" onClick={() => void sentShare.refetch()}>重新读取分享链接</button></p> : null}
      {sentShare.data && !sentShare.isError ? <ShareLinkControl id={sentShare.data.item.id} url={sentShare.data.item.share_url} /> : null}
    </> : null}
    <form className="oc-sharing-form" onSubmit={(event) => { event.preventDefault(); if (!invalid && editable && !stale && !fileDirty) update.mutate(false); }}>
      <label>收件人的 OC 账号 ID（每行一个）<small>对方在自己的「用户中心 › 账号信息」里可以看到并复制；这里暂不支持填邮箱。</small><textarea rows={2} value={to} disabled={!editable || busy || fileDirty}
        onChange={(event) => { setTo(event.target.value); setReview(null); setConsent(false); }} /></label>
      <label>主题<input required value={subject} disabled={!editable || busy || fileDirty} onChange={(event) => { setSubject(event.target.value); setReview(null); setConsent(false); }} /></label>
      <label>正文<textarea rows={8} value={body} disabled={!editable || busy || fileDirty} onChange={(event) => { setBody(event.target.value); setReview(null); setConsent(false); }} /></label>
      {invalid ? <p role="alert">{invalid}</p> : null}
      <div className="oc-sharing-actions">
        <button type="submit" className="primary" disabled={busy || fileDirty || stale || !editable || !dirty || Boolean(invalid)}>保存这一版草稿</button>
        <button type="button" disabled={busy || fileDirty || !editable || (!dirty && !stale)} onClick={discard}>放弃未保存的修改</button>
        <button type="button" disabled={busy || fileDirty || stale || !editable || dirty} onClick={() => setConfirm("refresh")}>更新附件到最新</button>
        <button type="button" disabled={busy || fileDirty || stale || !editable} onClick={() => setConfirm("delete")}>删除草稿</button>
      </div>
    </form>
    <AttachmentScope attachments={draft.attachments} fileButtonsDisabled={busy || fileDirty} onOpenFile={(path) => {
      setReview(null); setConsent(false); onNavigate(shareDraftHref(draft.id, path));
    }} />
    <section aria-label="下载附件检查">
      <button type="button" disabled={busy || fileDirty || dirty || stale} onClick={() => void packageDownload.download()}>
        {packageDownload.busy ? "正在准备附件…" : "下载附件检查"}</button>
      <p>把这一版附件打包下载到本机，便于完整检查图片等不能在这里预览的文件。下载不会上传任何内容，也不会改动来源。</p>
      {packageDownload.message ? <p role="status">{packageDownload.message}</p> : null}
      {packageDownload.error ? <p role="alert">{packageDownload.error}</p> : null}
    </section>
    {filePath ? <DraftFileEditor key={`${filePath}:${draft.revision}`} draft={draft} path={filePath} editable={editable && !dirty && !stale && !busy}
      onDirty={setFileDirty} onClose={() => { onNavigate(shareDraftHref(draft.id)); setFileDirty(false); }}
      onSaved={(value) => {
        setReview(null); setConsent(false); onNavigate(shareDraftHref(draft.id)); setFileDirty(false);
        setNotice("附件里的这个文件已保存，来源的项目或团队没有改动。草稿进入新的一版，发送前需要重新核对。");
        void refresh(value);
      }} /> : null}
    <section className="oc-sharing-agent"><h2>交给 Agent 修改</h2><label>修改任务<input value={task} onChange={(event) => setTask(event.target.value)} /></label>
      <button type="button" disabled={busy || fileDirty || stale || !editable || dirty || !task.trim()} onClick={() => {
        setNotice("");
        void getPlatformBridge().copyText(draftAgentTask(draft, task)).then(() => setNotice("已复制给 Agent 的一句话；分享没有发出。"),
          (reason: unknown) => setNotice(`复制失败：${sharingFailure(reason)}`));
      }}>复制给 Agent</button><p>复制的只是这份草稿的位置和你的要求，不含正文和附件。Agent 可以帮你改草稿，但不能替你发送。</p></section>
    <section className="oc-sharing-send"><h2>发送</h2>
      <p>发送会把这一版的正文、收件人和附件上传到官方分享服务，由它转交给收件人。内容在官方服务上加密保管，但不是端到端加密。发出后可以撤回：撤回和到期能阻止之后的查看与下载，收不回对方已经下载或导入的内容。</p>
      {!status?.can_send && !sendOutcome ? <p role="status">现在还不能发送：{status?.reason || "账号尚未验证"}。草稿仍保存在这台 OC 上。</p> : null}
      {sendOutcome ? <CommittedSharingNotice failure={sendOutcome} verifyLabel="查看已发送的分享" onVerify={() => {
        onNavigate(userHref("sent", sendOutcome.result?.kind === "share" ? sendOutcome.result.share_id : undefined));
      }} /> : null}
      {dirty ? <p role="status">有未保存的修改，保存后才能发送。</p> : null}
      {fileDirty ? <p role="status">附件里还有未保存的修改，保存后才能发送。</p> : null}
      <button type="button" className="primary" disabled={busy || Boolean(sendOutcome) || fileDirty || stale || dirty || !status?.can_send || !draft.recipients.length
        || (draft.status !== "draft" && draft.status !== "failed" && draft.status !== "unknown") || Boolean(invalid)}
        onClick={beginReview}>{draft.status === "unknown" ? "核对并重试这次发送" : "核对并发送…"}</button>
    </section>
    {notice ? <p role="status">{notice}</p> : null}
    {[update, remove].map((mutation, index) => mutation.isError ? <p key={index} role="alert">{sharingFailure(mutation.error)} 请重新读取并核对后再操作。</p> : null)}
    {send.isError && !sendOutcome ? <p role="alert">{sharingFailure(send.error)} 请先重新读取，确认是否已经发出；这里不会自动重发。</p> : null}
    <Dialog open={review !== null} title="发送前核对" onOpenChange={(open) => { if (!open && !send.isPending) { setReview(null); setConsent(false); } }}>
      <div className="oc-sharing-confirm"><h2>发送前核对</h2>
        <p>发给：{draft.recipients.join("、")}</p><p>主题：{draft.subject}</p><pre>{draft.body}</pre>
        <p>第 {review?.revision} 版 · 附件共 <ByteSize value={draft.attachments.reduce((sum, item) => sum + item.size, 0)} /></p>
        <details><summary>校验信息</summary><p>附件校验码 <code>{review?.digest}</code></p></details>
        <AttachmentScope attachments={draft.attachments} />
        <p>只上传上面的正文和附件清单，别的内容不会离开这台 OC。</p>
        <label>有效期<select value={expires} disabled={send.isPending} onChange={(event) => setExpires(Number(event.target.value))}>
          <option value={1}>1 天</option><option value={7}>7 天</option><option value={30}>30 天</option></select></label>
        <label className="oc-sharing-check"><input type="checkbox" checked={consent} disabled={send.isPending} onChange={(event) => setConsent(event.target.checked)} />
          我已核对收件人、正文和附件，同意上传并发送这一版。</label>
        <div className="oc-sharing-actions"><button type="button" disabled={send.isPending} onClick={() => { setReview(null); setConsent(false); }}>取消</button>
          <button type="button" className="primary" disabled={!consent || send.isPending} data-diagnostic-action="人工发送分享" onClick={() => send.mutate()}>
            {send.isPending ? "正在发送…" : "确认发送"}</button></div>
      </div>
    </Dialog>
    <Dialog open={confirm !== null} title={confirm === "refresh" ? "更新附件？" : "删除草稿？"}
      onOpenChange={(open) => { if (!open && !busy) setConfirm(null); }}>
      <h2>{confirm === "refresh" ? "更新附件？" : "删除草稿？"}</h2>
      <p>{confirm === "refresh" ? "会按原来选定的范围重新读取来源，用最新内容替换附件；你在草稿里对附件做的修改也会被替换。之后需要重新核对再发送。"
        : "只删除这台 OC 上的这份草稿，删除后不能恢复。已经发出的分享不受影响；要收回已发出的分享，请在「已发送的分享」里撤回。"}</p>
      <button type="button" disabled={busy} onClick={() => setConfirm(null)}>取消</button>
      <button type="button" disabled={busy} onClick={() => confirm === "refresh" ? update.mutate(true) : remove.mutate()}>确认{confirm === "refresh" ? "更新附件" : "删除"}</button>
      {update.isError || remove.isError ? <p role="alert">{sharingFailure(update.error || remove.error)}</p> : null}
    </Dialog>
  </article>;
}

function DraftDetail({ id, status, onNavigate, filePath }: {
  readonly id: string; readonly status: SharingStatus | undefined; readonly onNavigate: (href: string) => void; readonly filePath: string;
}) {
  const read = useQuery(sharingQueries.draft(id));
  return <>{read.isPending ? <p role="status">正在读取草稿…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button onClick={() => void read.refetch()}>重新读取</button></p> : null}
    {read.data ? <DraftEditor key={id} draft={read.data.draft} status={status} onNavigate={onNavigate} filePath={filePath} /> : null}</>;
}

function ShareDetail({ id, folder, onNavigate, importRequested, accountId }: {
  readonly id: string; readonly folder: MailboxFolder; readonly onNavigate: (href: string) => void;
  readonly importRequested: boolean; readonly accountId: string | undefined;
}) {
  const client = useQueryClient();
  const read = useQuery(sharingQueries.item(id));
  const item = read.data?.item;
  const mine = Boolean(item && accountId && item.sender_account_id === accountId);
  const [revoking, setRevoking] = useState(false);
  const revoke = useOperationMutation({
    mutationFn: () => sharingApi.revoke(id),
    retry: false,
    onSuccess: async (value) => {
      setRevoking(false);
      client.setQueryData(sharingKeys.item(id), (current: { readonly item: typeof value.item } | undefined) =>
        current ? { item: { ...current.item, ...value.item } } : current);
      await client.invalidateQueries({ queryKey: sharingKeys.all });
    },
  });
  const flow = useShareImportPreview(item, importRequested && !read.isError && !read.isFetching);
  const preview = flow.preview;
  return <article className="oc-account-object">
    <div className="oc-region-bar"><button type="button" onClick={() => onNavigate(userHref(folder))}>← {folder === "inbox" ? "收件箱" : "发件箱"}</button></div>
    {read.isPending ? <p role="status">正在读取分享…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button onClick={() => void read.refetch()}>重新读取</button></p> : null}
    {item ? <><h1 tabIndex={-1} data-restoration-key="surface-title">{item.subject || "无主题"}</h1>
      <dl><div><dt>发件人</dt><dd><code>{item.sender_account_id}</code></dd></div><div><dt>收件人</dt><dd>{item.recipients.join("、")}</dd></div>
        <div><dt>发送时间</dt><dd>{item.created_at}</dd></div><div><dt>有效期至</dt><dd>{item.expires_at}</dd></div>
        <div><dt>附件</dt><dd><ByteSize value={item.package_size} /></dd></div></dl>
      <details><summary>校验信息</summary><p>来自 OC <code>{item.source_instance_id}</code> 的第 {item.draft_revision} 版草稿 · 附件校验码 <code>{item.package_digest}</code></p></details>
      {item.body ? <pre className="oc-sharing-body">{item.body}</pre> : null}
      <ShareLinkControl id={item.id} url={item.share_url} />
      {importRequested ? <p role="status">你是从分享链接过来的。这里先给你看导入预览，确认之后才会真正导入。</p> : null}
      <ShareLocalStatus local={item.local} onNavigate={onNavigate} />
      <button type="button" disabled={read.isFetching || flow.busy} onClick={() => void read.refetch()}>重新读取</button>
      {item.revoked_at ? <p role="alert">这份分享已于 {item.revoked_at} 撤回，不能再查看或下载。之前已经导入的内容不受影响。</p>
        : Date.parse(item.expires_at) <= Date.now() ? <p role="alert">这份分享已过期，不能再下载或导入。</p> : <>
          <p>收到分享不会自动导入。先预览，确认后才写入这台 OC；同一份分享再打开一次，不会变成第二个项目。</p>
          {!flow.copying ? <>
            {!item.local?.preview_id && flow.defaultAllowed ? <label>新项目的标识（可不填；不会覆盖已有的同名项目）<input value={flow.target}
              disabled={flow.busy || preview !== null} onChange={(event) => flow.setTarget(event.target.value)} placeholder="不填则自动取名" /></label> : null}
            <button type="button" disabled={flow.busy || preview !== null || !flow.defaultAllowed} onClick={flow.prepareDefault}>
              {flow.readExisting ? "查看上次的预览和结果" : flow.needsRenew ? "重新预览" : "下载并预览"}</button>
            {flow.canCopy ? <button type="button" disabled={flow.busy} onClick={flow.beginCopy}>另存为一个新项目…</button> : null}
          </> : <section aria-label="另存为新项目">
            <h2>另存为一个新项目</h2><p>已导入的项目{flow.existingSlug ? `「${flow.existingSlug}」` : ""}不会被替换。请给新项目填一个不同的标识。</p>
            <label>新项目的标识<input required value={flow.target} disabled={flow.busy || preview !== null}
              onChange={(event) => flow.setTarget(event.target.value)} /></label>
            {flow.sameCopyTarget ? <p role="alert">这个标识和已导入的项目相同。要看那个项目，请返回查看上次的结果；要另存，请换一个标识。</p> : null}
            <button type="button" disabled={flow.busy || preview !== null || !flow.target.trim() || flow.sameCopyTarget}
              onClick={() => flow.prepare.mutate(true)}>预览新项目</button>
            <button type="button" disabled={flow.busy} onClick={flow.cancelCopy}>取消</button>
          </section>}
        </>}
      {flow.restored.isFetching ? <p role="status">正在读取上次的预览…</p> : null}
      {flow.restored.isError && !flow.copying ? <p role="alert">上次的预览没有读出来：{sharingFailure(flow.restored.error)}
        <button type="button" onClick={flow.restore}>再读一次</button></p> : null}
      {flow.prepare.isError ? <p role="alert">{sharingFailure(flow.prepare.error)}</p> : null}
      {preview ? <ImportReview key={preview.id} preview={preview} local={flow.copying ? undefined : item.local}
        onClose={flow.close} onNavigate={onNavigate} /> : null}
      {mine && !item.revoked_at && Date.parse(item.expires_at) > Date.now() ? <section aria-label="撤回分享">
        <button type="button" disabled={revoke.isPending} onClick={() => setRevoking(true)}>撤回这份分享</button>
        <p>撤回后，收件人不能再查看或下载。对方已经下载或导入的内容收不回来。</p>
      </section> : null}
      {revoke.isError ? <p role="alert">没有撤回成功：{sharingFailure(revoke.error)} 请重新读取后再试。</p> : null}
      <Dialog open={revoking} title="撤回这份分享？" onOpenChange={(open) => { if (!open && !revoke.isPending) setRevoking(false); }}>
        <h2>撤回这份分享？</h2>
        <p>「{item.subject || "无主题"}」将立即对 {item.recipients.join("、")} 失效，且不能恢复；要再分享需要重新发送。对方已经下载或导入的内容不受影响。</p>
        <button type="button" disabled={revoke.isPending} onClick={() => setRevoking(false)}>取消</button>
        <button type="button" className="primary" disabled={revoke.isPending} data-diagnostic-action="撤回分享" onClick={() => revoke.mutate()}>
          {revoke.isPending ? "正在撤回…" : "确认撤回"}</button>
      </Dialog>
    </> : null}
  </article>;
}

export function UserCenterPage({ route, onNavigate }: {
  readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  const status = useQuery(sharingQueries.status());
  const view = route.params.user_view || "inbox";
  const folder: MailboxFolder = view === "sent" ? "sent" : "inbox";
  const importing = route.params.share_intent === "import";
  const expectedInstance = importing ? route.params.share_instance : undefined;
  const targetReady = !expectedInstance || status.data?.instance_id === expectedInstance;
  if (view === "account" || view === "bindings") return <div className="oc-account-page">{view === "account" ? <AccountInformation /> : <AccountBindings />}</div>;
  return <div className="oc-account-page" aria-label={`用户中心${folder === "inbox" ? "收件箱" : "发件箱"}`}>
    {status.isPending ? <p role="status">正在确认分享账号…</p> : null}
    {status.isError ? <p role="alert">分享状态读取失败：{sharingFailure(status.error)} <button onClick={() => void status.refetch()}>重新读取</button></p> : null}
    {status.data ? <SharingAvailability status={status.data} /> : null}
    {route.params.draft && view === "sent" ? <DraftDetail key={route.params.draft} id={route.params.draft} filePath={route.params.draft_path || ""} status={status.data} onNavigate={onNavigate} />
      : route.params.share ? targetReady
        ? <ShareDetail key={route.params.share} id={route.params.share} folder={folder} onNavigate={onNavigate}
          accountId={status.data?.account?.id} importRequested={importing && status.data?.enabled === true} />
        : <p role={status.data ? "alert" : "status"}>{status.data
          ? status.data.instance_id === null ? `这台 OC 还不能接收分享：${status.data.reason || "请先登录并验证账号"} 这份分享没有被读取或导入。`
            : "链接里选的不是这台 OC，所以这里没有读取或导入这份分享。请回到官网的分享页，重新选择要导入到哪台 OC。"
          : "正在确认链接里选的是不是这台 OC…"}</p>
      : <><header className="oc-account-heading"><h1 tabIndex={-1} data-restoration-key="surface-title">{folder === "inbox" ? "收件箱" : "发件箱"}</h1>
        <p>你和别人之间往来的项目与团队分享。草稿和导入结果只保存在这台 OC 上；发出去的分享由官方分享服务转交。</p></header>
        {folder === "sent" ? <DraftList onNavigate={onNavigate} /> : null}
        <Mailbox folder={folder} enabled={status.data?.enabled === true && status.data.account !== null} onNavigate={onNavigate} /></>}
  </div>;
}
