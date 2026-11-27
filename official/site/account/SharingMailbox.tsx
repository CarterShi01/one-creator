import { useEffect, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { HomeView } from "@oc/contract/home";
import type { ShareFolder, ShareRecord } from "../../identity/contract/sharing";
import { officialLoginUrl } from "./api";
import { sharingApi, SharingApiError } from "./api/sharing.api";
import { useT } from "./i18n";
import { ShareLink } from "./ShareLink";

export async function downloadSharePackage(item: ShareRecord): Promise<void> {
  const blob = await sharingApi.package(item);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = `${item.id}.ocpkg`;
  document.body.append(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function availability(item: ShareRecord, now: number): "revoked" | "expired" | "available" {
  return item.revoked_at !== null ? "revoked" : Date.parse(item.expires_at) <= now ? "expired" : "available";
}

export function SharingMailbox({ home }: { readonly home: HomeView }) {
  const { t, language } = useT();
  const accountId = home.account.id;
  const queryClient = useQueryClient();
  const [folder, setFolder] = useState<ShareFolder>("inbox");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const [downloadBusy, setDownloadBusy] = useState(false);
  const [downloaded, setDownloaded] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => window.clearInterval(timer);
  }, []);
  const status = useQuery({
    queryKey: ["sharing", accountId, "status"],
    queryFn: ({ signal }) => sharingApi.status(accountId, signal), retry: false,
  });
  const mailbox = useInfiniteQuery({
    queryKey: ["sharing", accountId, "mailbox", folder],
    queryFn: ({ pageParam, signal }) => sharingApi.mailbox(folder, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: status.isSuccess, retry: false,
  });
  const detailKey = ["sharing", accountId, "item", selectedId];
  const detail = useQuery({
    queryKey: detailKey, queryFn: ({ signal }) => sharingApi.item(selectedId!, signal),
    enabled: status.isSuccess && selectedId !== null, retry: false,
  });
  const revoke = useMutation({
    mutationFn: (id: string) => sharingApi.revoke(id),
    onSuccess: async (result) => {
      queryClient.setQueryData(["sharing", accountId, "item", result.item.id], result);
      setConfirmRevoke(false);
      await queryClient.invalidateQueries({ queryKey: ["sharing", accountId, "mailbox"] });
    },
  });
  const stateLabel = (state: ReturnType<typeof availability>) => state === "revoked"
    ? t("Revoked", "已撤回") : state === "expired" ? t("Expired", "已到期") : t("Available", "可下载");
  const date = (value: string) => new Date(value).toLocaleString(language === "zh" ? "zh-CN" : "en");
  const problem = (error: unknown) => error instanceof SharingApiError && error.code === "sharing_disabled"
    ? t("Official sharing is not configured. Your OC and its private drafts are not affected.", "官方分享尚未配置，暂不可用。你的 OC 和私有草稿不受影响。")
    : error instanceof SharingApiError && error.status === 401
      ? t("Your official session changed or expired. Sign in again before continuing.", "官方会话已变化或过期，请重新登录后继续。")
      : error instanceof SharingApiError && error.status === 410
        ? t("This package was revoked or expired. No new download is available.", "此资源包已撤回或到期，无法再下载。")
        : error instanceof SharingApiError && error.status === 404
          ? t("This share is no longer available to this account.", "此账号无法访问这封分享。")
          : t("Sharing could not be loaded. This is not an empty mailbox. Please try again.", "分享加载失败，不代表信箱为空。请重试。");
  const retry = (error: unknown, run: () => void) => <div className="notice notice-bad" role="alert">
    <p>{problem(error)}</p>
    <button className="link" type="button" onClick={run}>{t("Try again", "重试")}</button>
    {error instanceof SharingApiError && error.status === 401
      ? <> · <a href={officialLoginUrl("/account")}>{t("Sign in again", "重新登录")}</a></> : null}
  </div>;
  function select(id: string | null) {
    setSelectedId(id); setConfirmRevoke(false); setDownloaded(false); setActionError(null); revoke.reset();
  }
  async function download(item: ShareRecord) {
    setDownloadBusy(true); setDownloaded(false); setActionError(null);
    try {
      await downloadSharePackage(item);
      setDownloaded(true);
    } catch (error) {
      setActionError(error);
      void detail.refetch();
    } finally { setDownloadBusy(false); }
  }
  const entries = mailbox.data?.pages.flatMap((page) => page.items) ?? [];
  const item = detail.data?.item;
  return <section className="sharing card" aria-labelledby="sharing-title" data-account-sharing>
    <header className="sharing-header">
      <div><h2 id="sharing-title">{t("Sharing inbox", "分享信箱")}</h2>
        <p>{t("Only messages explicitly sent through OC. Private drafts and other work stay on your OC.",
          "这里只显示已明确发送的分享，私有草稿和其他工作仍留在你的 OC。")}</p></div>
      <button className="btn btn-ghost" type="button" onClick={() => {
        void status.refetch(); if (status.isSuccess) void mailbox.refetch(); if (selectedId) void detail.refetch();
      }}>{t("Refresh sharing", "刷新信箱")}</button>
    </header>
    <div className="sharing-account">
      <label htmlFor="sharing-account-id">{t("Your OC account ID", "你的 OC 账号 ID")}</label>
      <div><input id="sharing-account-id" readOnly value={accountId} onFocus={(event) => event.currentTarget.select()} />
        <button className="btn btn-ghost" type="button" onClick={() => {
          setCopyState("idle");
          void navigator.clipboard?.writeText(accountId).then(() => setCopyState("copied"), () => setCopyState("failed"));
          if (!navigator.clipboard) setCopyState("failed");
        }}>{t("Copy account ID", "复制账号 ID")}</button></div>
      {copyState !== "idle" ? <p role="status">{copyState === "copied" ? t("Account ID copied.", "账号 ID 已复制。")
        : t("Clipboard is unavailable. Select the ID above and copy it manually.", "剪贴板不可用，请选中上方 ID 手动复制。")}</p> : null}
    </div>
    {status.isPending ? <p role="status" aria-busy="true">{t("Checking official sharing…", "正在检查官方分享…")}</p>
      : status.isError ? retry(status.error, () => { void status.refetch(); }) : <>
        <div className="sharing-folders" role="group" aria-label={t("Mailbox folders", "信箱分类")}>
          <button type="button" className="btn btn-ghost" aria-pressed={folder === "inbox"} disabled={downloadBusy || revoke.isPending} onClick={() => {
            setFolder("inbox"); select(null);
          }}>{t("Received", "收件箱")}</button>
          <button type="button" className="btn btn-ghost" aria-pressed={folder === "sent"} disabled={downloadBusy || revoke.isPending} onClick={() => {
            setFolder("sent"); select(null);
          }}>{t("Sent", "已发送")}</button>
        </div>
        {mailbox.isPending ? <p role="status" aria-busy="true">{t("Loading messages…", "正在加载信件…")}</p> : null}
        {mailbox.isError ? retry(mailbox.error, () => { void mailbox.refetch(); }) : null}
        {mailbox.isSuccess && entries.length === 0 ? <p className="sharing-empty" role="status">
          {folder === "inbox" ? t("No received shares yet.", "暂未收到分享。") : t("No sent shares yet. Send from your own OC after review.", "暂未发送分享。请回自己的 OC 审阅后发送。")}
        </p> : null}
        {entries.length ? <ul className="sharing-list">
          {entries.map((entry) => <li key={entry.id}><button type="button" aria-current={selectedId === entry.id ? "true" : undefined}
            disabled={downloadBusy || revoke.isPending} onClick={() => select(entry.id)} data-share-id={entry.id}>
            <strong>{entry.subject || t("(No subject)", "（无主题）")}</strong>
            <span className="sharing-state" data-share-state={availability(entry, now)}>{stateLabel(availability(entry, now))}</span>
            <small>{folder === "inbox" ? entry.sender_account_id : entry.recipients.join(", ")} · {date(entry.created_at)}</small>
          </button></li>)}
        </ul> : null}
        {mailbox.hasNextPage ? <button className="btn btn-ghost" type="button" disabled={mailbox.isFetchingNextPage}
          onClick={() => { void mailbox.fetchNextPage(); }}>{t("Load more shares", "加载更多分享")}</button> : null}
        {selectedId ? <article className="sharing-detail" aria-label={t("Share details", "分享详情")}>
          <button className="link" type="button" disabled={downloadBusy || revoke.isPending} onClick={() => select(null)}>{t("Close details", "关闭详情")}</button>
          {detail.isPending ? <p role="status">{t("Loading details…", "正在加载详情…")}</p>
            : detail.isError ? retry(detail.error, () => { void detail.refetch(); }) : item ? <>
              <h3>{item.subject || t("(No subject)", "（无主题）")}</h3>
              <p className="sharing-state" data-share-state={availability(item, now)}>{stateLabel(availability(item, now))}</p>
              <dl className="sharing-facts">
                <div><dt>{t("From", "发件人")}</dt><dd>{item.sender_account_id}</dd></div>
                <div><dt>{t("To", "收件人")}</dt><dd>{item.recipients.join(", ")}</dd></div>
                <div><dt>{t("Sent at", "发送时间")}</dt><dd>{date(item.created_at)}</dd></div>
                <div><dt>{t("Expires at", "到期时间")}</dt><dd>{date(item.expires_at)}</dd></div>
                {item.revoked_at ? <div><dt>{t("Revoked at", "撤回时间")}</dt><dd>{date(item.revoked_at)}</dd></div> : null}
                <div><dt>{t("Package size", "资源包大小")}</dt><dd>{item.package_size.toLocaleString()} bytes</dd></div>
                <div><dt>SHA-256</dt><dd><code>{item.package_digest}</code></dd></div>
              </dl>
              <div className="sharing-body">{item.body || t("(No message body)", "（无正文）")}</div>
              <ShareLink key={item.id} url={item.share_url} />
              <p className="fine">{t("Revoking or expiry blocks future downloads only. Previously downloaded copies cannot be recalled.",
                "撤回或到期只阻止未来下载，已下载的副本无法召回。")}</p>
              {actionError ? retry(actionError, () => { setActionError(null); void detail.refetch(); }) : null}
              {revoke.isError ? retry(revoke.error, () => revoke.mutate(item.id)) : null}
              <div className="sharing-actions">
                <button className="btn btn-primary" type="button" disabled={availability(item, now) !== "available" || downloadBusy || revoke.isPending}
                  onClick={() => { void download(item); }}>{downloadBusy ? t("Downloading…", "正在下载…") : t("Download package", "下载资源包")}</button>
                {item.sender_account_id === accountId && item.revoked_at === null && !confirmRevoke
                  ? <button className="btn btn-ghost" type="button" onClick={() => setConfirmRevoke(true)}>{t("Revoke share", "撤回分享")}</button> : null}
              </div>
              {confirmRevoke && item.revoked_at === null ? <div className="notice">
                <p>{t("Stop future downloads for every recipient? Existing downloaded copies will remain.", "停止所有收件人未来的下载？已经下载的副本仍会保留。")}</p>
                <div className="sharing-actions"><button className="btn btn-ghost" type="button" disabled={revoke.isPending}
                  onClick={() => setConfirmRevoke(false)}>{t("Cancel", "取消")}</button>
                <button className="btn btn-primary" type="button" disabled={revoke.isPending}
                  onClick={() => revoke.mutate(item.id)}>{t("Confirm revoke", "确认撤回")}</button></div>
              </div> : null}
              {downloaded ? <p className="notice" role="status">{t("Package download started. Nothing has been installed or imported.",
                "已开始下载资源包，尚未安装或导入任何内容。")}</p> : null}
            </> : null}
        </article> : null}
      </>}
    <aside className="sharing-import">
      <h3>{t("Import in your own OC", "回自己的 OC 导入")}</h3>
      <p>{t("Open User center → Inbox in your OC to preview and import a received share. Reading here works even when no OC is online. Downloading a file does not install it.",
        "请在自己的 OC 中打开「用户中心 → 收件箱」，先预览再导入。即使没有 OC 在线，也可以在这里阅读官方收件。下载文件不等于安装。")}</p>
      {home.instances.length ? <ul>{home.instances.map((instance) => <li key={instance.id}>
        <a href={`/api/home/cockpits/${encodeURIComponent(instance.id)}/open`}>{t("Open", "打开")} {instance.name}</a>
      </li>)}</ul> : <a href="/#downloads">{t("Get an OC for importing", "获取 OC 后再导入")}</a>}
    </aside>
  </section>;
}
