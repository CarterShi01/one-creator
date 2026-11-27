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
  if (!enabled && !mailbox.data) return <p>官方收发索引当前不可用。配置和验证账号后，可在此读取；本实例草稿不受影响。</p>;
  return <section aria-label={folder === "inbox" ? "收到的分享" : "官方已发送记录"}>
    <div className="oc-region-bar"><strong>{folder === "inbox" ? "收到的分享" : "官方已发送记录"}</strong>
      <button type="button" disabled={!enabled || mailbox.isFetching} onClick={() => void mailbox.refetch()}>重新读取</button></div>
    {mailbox.isPending ? <p role="status">正在读取分享索引…</p> : null}
    {mailbox.isError ? <p role="alert">{sharingFailure(mailbox.error)} 已显示的记录可能不是最新结果。</p> : null}
    {!mailbox.isPending && !mailbox.isError && !items.length ? <p>还没有{folder === "inbox" ? "收到" : "发送"}分享。</p> : null}
    <ul className="oc-sharing-list">{items.map((item) => <li key={item.id}>
      <button type="button" onClick={() => onNavigate(userHref(folder, item.id))}><strong>{item.subject || "无主题"}</strong>
        <span>{folder === "inbox" ? `来自 ${item.sender_account_id}` : `发给 ${item.recipients.join("、")}`}</span>
        <small>{item.created_at} · 来源实例 {item.source_instance_id} · {item.revoked_at ? "已撤回" : Date.parse(item.expires_at) <= Date.now() ? "已过期" : "可查看"}</small></button>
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
  return <section aria-label="本实例草稿">
    <div className="oc-region-bar"><strong>本实例草稿</strong><label>状态 <select value={filter} onChange={(event) => setFilter(event.target.value)}>
      <option value="">全部</option>{Object.entries(DRAFT_STATUS_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <button type="button" disabled={drafts.isFetching} onClick={() => void drafts.refetch()}>重新读取</button></div>
    {drafts.isPending ? <p role="status">正在读取本实例草稿…</p> : null}
    {drafts.isError ? <p role="alert">{sharingFailure(drafts.error)} 不会用空列表代替读取失败。</p> : null}
    {!drafts.isPending && !drafts.isError && !rows.length ? <p>没有符合状态的草稿。在项目或团队选中对象后，从 Action「生成分享草稿」开始。</p> : null}
    <ul className="oc-sharing-list">{rows.map((draft) => <li key={draft.id}><button type="button" onClick={() => onNavigate(shareDraftHref(draft.id))}>
      <strong>{draft.subject || draft.source_title}</strong><span>{DRAFT_STATUS_LABEL[draft.status]} · 版本 {draft.revision} · {draft.source_title}</span>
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
  const stateLabel = sendOutcome ? sendOutcome.result?.kind === "share" ? "中心已接受，回执待核对" : "更改已发生，回执待核对" : DRAFT_STATUS_LABEL[draft.status];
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
    onSuccess: async (value) => { setConfirm(null); setReview(null); setConsent(false); setNotice("已保存这一版草稿，发送前请核对最新 revision 和摘要。"); await refresh(value.draft); },
    onError: () => { setReview(null); setConsent(false); },
  });
  const send = useOperationMutation({
    mutationFn: async (_input: void, operation) => {
      if (sendOutcome) throw new Error("官方已报告更改发生，请先核对既有发送记录，不能再次发送。");
      if (!review || !consent || dirty || stale || fileDirty) throw new Error("请先保存修改并核对这一版内容。");
      const request = reviewedSendRequest(draft, review, expires);
      const current = await sharingApi.status();
      if (!current.can_send) throw new Error(current.reason || "当前账号不能发送。");
      return operation.run(() => sharingApi.sendDraft(request));
    },
    retry: false,
    onSuccess: async (value) => {
      setReview(null); setConsent(false); setSendOutcome(null);
      setNotice(`服务器状态：${DRAFT_STATUS_LABEL[value.draft.status]}。${value.replayed ? "这是同一发送意图的回执，不是第二封分享。" : ""}`);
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
      setSendOutcome(null); resetSend(); setNotice("已核对同一 share_id / intent_id 的发送回执。");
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
      <strong>{stateLabel} · 版本 {draft.revision}</strong>
      <button type="button" disabled={busy || fileDirty} onClick={() => void client.invalidateQueries({ queryKey: sharingKeys.draft(draft.id) })}>重新读取服务器版本</button></div>
    <h1 tabIndex={-1} data-restoration-key="surface-title">{draft.source_title}的分享草稿</h1>
    <p>资源来自 <code>{draft.source_ref}</code>。附件是创建时固定的本地快照；源对象的后续修改不会自动替换附件。
      如需新版本，请明确更新附件并重新核对。</p>
    {source.data && draft.attachments.some((attachment) => attachment.source_revision !== source.data)
      ? <p role="status">来源已有更新（当前版本 {source.data}）。附件仍是固定旧版本，不会自动替换；若要发送新版，请主动更新附件后重新核对。</p> : null}
    {source.isError ? <p role="alert">无法确认当前来源版本：{sharingFailure(source.error)} 附件不会自动替换。</p> : null}
    {draft.error ? <p role="alert">最近一次结果：{draft.error}</p> : null}
    {stale ? <p role="alert">服务器草稿已更新到 revision {draft.revision}，你未保存的修改仍基于 revision {expectedRevision}。
      不会自动覆盖 Agent 的新版本；请核对后放弃本地修改并载入新版本。</p> : null}
    {!sendOutcome && (draft.status === "unknown" || draft.status === "sending") ? <p role="status">这次发送可能已到达官方服务。请先重新读取结果，不要创建新草稿重复发送；核对后查询 / 重试仍使用同一发送意图。</p> : null}
    {draft.status === "sent" && draft.share_id ? <>
      {sentShare.isPending ? <p role="status">正在读取已发送记录的官网链接…</p> : null}
      {sentShare.isError ? <p role="alert">分享链接读取失败：{sharingFailure(sentShare.error)} <button type="button" onClick={() => void sentShare.refetch()}>重新读取分享链接</button></p> : null}
      {sentShare.data && !sentShare.isError ? <ShareLinkControl id={sentShare.data.item.id} url={sentShare.data.item.share_url} /> : null}
    </> : null}
    <form className="oc-sharing-form" onSubmit={(event) => { event.preventDefault(); if (!invalid && editable && !stale && !fileDirty) update.mutate(false); }}>
      <label>收件人的 OC 账号 ID（每行一个，不是邮箱）<textarea rows={2} value={to} disabled={!editable || busy || fileDirty}
        onChange={(event) => { setTo(event.target.value); setReview(null); setConsent(false); }} /></label>
      <label>主题<input required value={subject} disabled={!editable || busy || fileDirty} onChange={(event) => { setSubject(event.target.value); setReview(null); setConsent(false); }} /></label>
      <label>正文<textarea rows={8} value={body} disabled={!editable || busy || fileDirty} onChange={(event) => { setBody(event.target.value); setReview(null); setConsent(false); }} /></label>
      {invalid ? <p role="alert">{invalid}</p> : null}
      <div className="oc-sharing-actions">
        <button type="submit" className="primary" disabled={busy || fileDirty || stale || !editable || !dirty || Boolean(invalid)}>保存这一版草稿</button>
        <button type="button" disabled={busy || fileDirty || !editable || (!dirty && !stale)} onClick={discard}>放弃未保存修改并载入服务器版本</button>
        <button type="button" disabled={busy || fileDirty || stale || !editable || dirty} onClick={() => setConfirm("refresh")}>更新附件到最新</button>
        <button type="button" disabled={busy || fileDirty || stale || !editable} onClick={() => setConfirm("delete")}>删除本地草稿</button>
      </div>
    </form>
    <AttachmentScope attachments={draft.attachments} fileButtonsDisabled={busy || fileDirty} onOpenFile={(path) => {
      setReview(null); setConsent(false); onNavigate(shareDraftHref(draft.id, path));
    }} />
    <section aria-label="下载附件包复核">
      <button type="button" disabled={busy || fileDirty || dirty || stale} onClick={() => void packageDownload.download()}>
        {packageDownload.busy ? "正在读取本地附件包…" : "下载附件包复核"}</button>
      <p>下载当前草稿的本地不可变 ZIP，二进制和超过 1 MiB 的文件可在外部完整复核。这次下载不会上传官方，也不修改来源对象。</p>
      {packageDownload.message ? <p role="status">{packageDownload.message}</p> : null}
      {packageDownload.error ? <p role="alert">{packageDownload.error}</p> : null}
    </section>
    {filePath ? <DraftFileEditor key={`${filePath}:${draft.revision}`} draft={draft} path={filePath} editable={editable && !dirty && !stale && !busy}
      onDirty={setFileDirty} onClose={() => { onNavigate(shareDraftHref(draft.id)); setFileDirty(false); }}
      onSaved={(value) => {
        setReview(null); setConsent(false); onNavigate(shareDraftHref(draft.id)); setFileDirty(false);
        setNotice("草稿附件副本已保存；源项目 / 团队未修改。revision 和包摘要已更新，旧发送确认失效。");
        void refresh(value);
      }} /> : null}
    <section className="oc-sharing-agent"><h2>交给 Agent 修改</h2><label>修改任务<input value={task} onChange={(event) => setTask(event.target.value)} /></label>
      <button type="button" disabled={busy || fileDirty || stale || !editable || dirty || !task.trim()} onClick={() => {
        setNotice("");
        void getPlatformBridge().copyText(draftAgentTask(draft, task)).then(() => setNotice("已复制同一份草稿的资源 ref、revision 和任务；没有发出分享。"),
          (reason: unknown) => setNotice(`复制失败：${sharingFailure(reason)}`));
      }}>复制资源与修改任务</button><p>只复制引用、版本和任务，不复制私有正文或附件。Agent 不获得最终发送能力。</p></section>
    <section className="oc-sharing-send"><h2>人工发送</h2>
      <p>发送会将这一版正文、收件人和资源包上传官方分享服务。服务端存储保护不等于端到端加密；撤回或到期只能阻止后续下载，不能删除别人已下载、导入或复制的内容。</p>
      {!status?.can_send && !sendOutcome ? <p role="status">当前不能发送：{status?.reason || "分享身份尚未确认"}。草稿仍留在本实例。</p> : null}
      {sendOutcome ? <CommittedSharingNotice failure={sendOutcome} verifyLabel="核对既有发送记录" onVerify={() => {
        onNavigate(userHref("sent", sendOutcome.result?.kind === "share" ? sendOutcome.result.share_id : undefined));
      }} /> : null}
      {dirty ? <p role="status">有未保存修改；保存后才能核对最终发送版本。</p> : null}
      {fileDirty ? <p role="status">附件文件还有未保存修改，不能发送旧快照冒充修改后的内容。</p> : null}
      <button type="button" className="primary" disabled={busy || Boolean(sendOutcome) || fileDirty || stale || dirty || !status?.can_send || !draft.recipients.length
        || (draft.status !== "draft" && draft.status !== "failed" && draft.status !== "unknown") || Boolean(invalid)}
        onClick={beginReview}>{draft.status === "unknown" ? "核对并重试同一发送意图" : "核对并发送…"}</button>
    </section>
    {notice ? <p role="status">{notice}</p> : null}
    {[update, remove].map((mutation, index) => mutation.isError ? <p key={index} role="alert">{sharingFailure(mutation.error)} 请重新读取并核对后再操作。</p> : null)}
    {send.isError && !sendOutcome ? <p role="alert">{sharingFailure(send.error)} 请先重新读取并核对既有发送状态，不会自动重试。</p> : null}
    <Dialog open={review !== null} title="核对这次上传与发送" onOpenChange={(open) => { if (!open && !send.isPending) { setReview(null); setConsent(false); } }}>
      <div className="oc-sharing-confirm"><h2>核对这次上传与发送</h2>
        <p>发给：{draft.recipients.join("、")}</p><p>主题：{draft.subject}</p><pre>{draft.body}</pre>
        <p>草稿版本 {review?.revision} · <code>{review?.digest}</code> · 总包大小 <ByteSize value={draft.attachments.reduce((sum, item) => sum + item.size, 0)} /></p>
        <AttachmentScope attachments={draft.attachments} />
        <p>上传范围仅限本次正文和附件清单。官方服务可保管并处理内容；不承诺零知识或撤回已下载的副本。</p>
        <label>有效期<select value={expires} disabled={send.isPending} onChange={(event) => setExpires(Number(event.target.value))}>
          <option value={1}>1 天</option><option value={7}>7 天</option><option value={30}>30 天</option></select></label>
        <label className="oc-sharing-check"><input type="checkbox" checked={consent} disabled={send.isPending} onChange={(event) => setConsent(event.target.checked)} />
          我已核对收件人、正文、范围、隐私和固定版本，同意上传并发送这一版。</label>
        <div className="oc-sharing-actions"><button type="button" disabled={send.isPending} onClick={() => { setReview(null); setConsent(false); }}>取消</button>
          <button type="button" className="primary" disabled={!consent || send.isPending} data-diagnostic-action="人工发送分享" onClick={() => send.mutate()}>
            {send.isPending ? "正在发送，请勿重复…" : "亲自确认发送这一版"}</button></div>
      </div>
    </Dialog>
    <Dialog open={confirm !== null} title={confirm === "refresh" ? "更新附件快照？" : "删除本地草稿？"}
      onOpenChange={(open) => { if (!open && !busy) setConfirm(null); }}>
      <h2>{confirm === "refresh" ? "更新附件快照？" : "删除本地草稿？"}</h2>
      <p>{confirm === "refresh" ? "会按原来的选定范围重新读取来源，替换包括草稿内独立编辑在内的附件快照，并递增 revision；先前发送确认失效，必须重新核对文件与摘要。"
        : "只删除本实例的这份草稿，不能恢复；不撤回已发送内容，不删除其他实例或接收者的副本。"}</p>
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

function ShareDetail({ id, folder, onNavigate, importRequested }: { readonly id: string; readonly folder: MailboxFolder; readonly onNavigate: (href: string) => void; readonly importRequested: boolean }) {
  const read = useQuery(sharingQueries.item(id));
  const item = read.data?.item;
  const flow = useShareImportPreview(item, importRequested && !read.isError && !read.isFetching);
  const preview = flow.preview;
  return <article className="oc-account-object">
    <div className="oc-region-bar"><button type="button" onClick={() => onNavigate(userHref(folder))}>← {folder === "inbox" ? "收件箱" : "发件箱"}</button></div>
    {read.isPending ? <p role="status">正在读取分享…</p> : null}
    {read.isError ? <p role="alert">{sharingFailure(read.error)} <button onClick={() => void read.refetch()}>重新读取</button></p> : null}
    {item ? <><h1 tabIndex={-1} data-restoration-key="surface-title">{item.subject}</h1>
      <dl><div><dt>发件账号</dt><dd><code>{item.sender_account_id}</code></dd></div><div><dt>收件账号</dt><dd>{item.recipients.join("、")}</dd></div>
        <div><dt>来源实例</dt><dd><code>{item.source_instance_id}</code></dd></div><div><dt>发送时间 / 到期</dt><dd>{item.created_at} / {item.expires_at}</dd></div>
        <div><dt>来源草稿版本</dt><dd>{item.draft_revision}</dd></div><div><dt>附件</dt><dd><ByteSize value={item.package_size} /> · <code>{item.package_digest}</code></dd></div></dl>
      <pre className="oc-sharing-body">{item.body}</pre>
      <ShareLinkControl id={item.id} url={item.share_url} />
      {importRequested ? <p role="status">分享导入接入：仅准备本地预览，仍须你确认后才会导入或安装。</p> : null}
      <ShareLocalStatus local={item.local} onNavigate={onNavigate} />
      <button type="button" disabled={read.isFetching || flow.busy} onClick={() => void read.refetch()}>重新读取当前实例状态</button>
      {item.revoked_at ? <p role="alert">此分享已于 {item.revoked_at} 撤回。已有本地副本不会被删除。</p>
        : Date.parse(item.expires_at) <= Date.now() ? <p role="alert">此分享已过期，不能再下载或导入。</p> : <>
          <p>收到分享不等于已安装。已有本地预览 / 回执优先只读恢复，不重下载；再次打开同一分享不自动生成第二份项目。</p>
          {!flow.copying ? <>
            {!item.local?.preview_id && flow.defaultAllowed ? <label>新项目标识（Project 包可选，不覆盖同名项目）<input value={flow.target}
              disabled={flow.busy || preview !== null} onChange={(event) => flow.setTarget(event.target.value)} placeholder="留空使用服务器建议" /></label> : null}
            <button type="button" disabled={flow.busy || preview !== null || !flow.defaultAllowed} onClick={flow.prepareDefault}>
              {flow.readExisting ? "查看本地预览 / 既有回执" : flow.needsRenew ? "重新预览原目标（不新复制）" : "下载并预览导入"}</button>
            {flow.canCopy ? <button type="button" disabled={flow.busy} onClick={flow.beginCopy}>明确复制到另一项目…</button> : null}
          </> : <section aria-label="明确新复制">
            <h2>复制为另一份项目</h2><p>旧目标 {flow.existingSlug || "未在回执中提供"} 不会被替换。只有明确填写不同 target_slug，才请求新复制。</p>
            <label>另一份项目的目标标识<input required value={flow.target} disabled={flow.busy || preview !== null}
              onChange={(event) => flow.setTarget(event.target.value)} /></label>
            {flow.sameCopyTarget ? <p role="alert">目标与本实例已有标识相同，请读取既有回执，不创建替代复制。</p> : null}
            <button type="button" disabled={flow.busy || preview !== null || !flow.target.trim() || flow.sameCopyTarget}
              onClick={() => flow.prepare.mutate(true)}>预览另一份项目复制</button>
            <button type="button" disabled={flow.busy} onClick={flow.cancelCopy}>取消新复制</button>
          </section>}
        </>}
      {flow.restored.isFetching ? <p role="status">正在读取本实例原预览，不重下载资源包…</p> : null}
      {flow.restored.isError && !flow.copying ? <p role="alert">本地预览读取失败：{sharingFailure(flow.restored.error)}
        <button type="button" onClick={flow.restore}>重新读取原预览</button></p> : null}
      {flow.prepare.isError ? <p role="alert">{sharingFailure(flow.prepare.error)}</p> : null}
      {preview ? <ImportReview key={preview.id} preview={preview} local={flow.copying ? undefined : item.local}
        onClose={flow.close} onNavigate={onNavigate} /> : null}
      <p>撤回和到期只能阻止未来访问，无法删除接收者已经下载、导入或复制的副本。当前版本未开放撤回按钮，不把删除本地草稿冒充撤回。</p>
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
    {status.isPending ? <p role="status">正在确认分享账号与实例状态…</p> : null}
    {status.isError ? <p role="alert">分享状态读取失败：{sharingFailure(status.error)} <button onClick={() => void status.refetch()}>重新读取</button></p> : null}
    {status.data ? <SharingAvailability status={status.data} /> : null}
    {route.params.draft && view === "sent" ? <DraftDetail key={route.params.draft} id={route.params.draft} filePath={route.params.draft_path || ""} status={status.data} onNavigate={onNavigate} />
      : route.params.share ? targetReady
        ? <ShareDetail key={route.params.share} id={route.params.share} folder={folder} onNavigate={onNavigate}
          importRequested={importing && status.data?.enabled === true} />
        : <p role={status.data ? "alert" : "status"}>{status.data
          ? status.data.instance_id === null ? `分享身份尚未就绪：${status.data.reason || "请先完成当前 OC 的账号与分享配置"} 没有读取或导入这份分享。`
            : "当前实例不是链接所选的目标 OC，没有读取或导入这份分享。请回官网重新选择自己的 OC。"
          : "正在核对链接所选的目标 OC；尚未准备导入。"}</p>
      : <><header className="oc-account-heading"><h1 tabIndex={-1} data-restoration-key="surface-title">{folder === "inbox" ? "收件箱" : "发件箱"}</h1>
        <p>人与人分享的 Project / Team 资源包，独立于自动化的 Agent 工作消息。索引来自官方；草稿与接收 / 导入结果仅留在当前实例，不跨实例同步。</p></header>
        {folder === "sent" ? <DraftList onNavigate={onNavigate} /> : null}
        <Mailbox folder={folder} enabled={status.data?.enabled === true && status.data.account !== null} onNavigate={onNavigate} /></>}
  </div>;
}
