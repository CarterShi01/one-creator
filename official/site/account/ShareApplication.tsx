import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { HomeView } from "@oc/contract/home";
import { shareImportAppHref, shareViewPath, validShareId } from "../../identity/contract/share-links";
import { forgetSession, rememberSession } from "../src/session-hint.js";
import { homeQueries, officialLoginUrl } from "./api";
import { sharingApi, SharingApiError } from "./api/sharing.api";
import { Page, SignIn } from "./HomeApplication";
import { ShareLink } from "./ShareLink";
import { downloadSharePackage } from "./SharingMailbox";
import { useT } from "./i18n";

function SharedResource({ id, home }: { readonly id: string; readonly home: HomeView }) {
  const { t } = useT();
  const [path, setPath] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now);
  const [download, setDownload] = useState<"idle" | "busy" | "done" | "failed">("idle");
  const read = useQuery({
    queryKey: ["sharing", home.account.id, "preview", id, path],
    queryFn: ({ signal }) => sharingApi.preview(home.account.id, id, path, signal),
    retry: false, staleTime: 0, gcTime: 0, refetchInterval: 15_000,
  });
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const current = !read.isError && read.data && read.data.item.revoked_at === null
    && Date.parse(read.data.item.expires_at) > now ? read.data : null;
  const error = read.error;
  const unavailable = !read.isPending && !current;
  return <Page home={home}>
    <a className="link" href="/account">{t("My OC account", "我的 OC 账号")}</a>
    {read.isPending ? <p role="status" aria-busy="true">{t("Checking access and reading the shared snapshot…", "正在检查权限并读取分享快照…")}</p> : null}
    {unavailable ? <section className="moment">
      <h1>{t("This share is unavailable", "无法查看此分享")}</h1>
      <p role="alert">{error instanceof SharingApiError && error.status === 401
        ? t("Your account changed or your session expired. Sign in again with a recipient account.", "账号已变化或登录已过期，请重新使用收件账号登录。")
        : error instanceof SharingApiError && error.status === 404
          ? t("The share does not exist or is not addressed to this account.", "分享不存在，或当前账号不在允许查看的名单内。")
          : error instanceof SharingApiError && error.status === 422
            ? t("The package cannot be safely previewed. No files have been executed or imported.", "资源包无法安全预览，没有执行或导入任何文件。")
            : error instanceof SharingApiError && error.status === 410 || read.data && Date.parse(read.data.item.expires_at) <= now
              ? t("The share was revoked or expired. Previously downloaded copies cannot be recalled.", "分享已撤回或到期，已下载的副本无法召回。")
              : t("Sharing could not be loaded. Please retry; this is not an empty share.", "分享暂时读取失败，请重试；这不代表分享为空。")}</p>
      {error instanceof SharingApiError && error.status === 401
        ? <a className="btn btn-primary" href={officialLoginUrl(shareViewPath(id))}>{t("Sign in again", "重新登录")}</a> : null}
      <button className="btn btn-ghost" type="button" onClick={() => void read.refetch()}>{t("Try again", "重试")}</button>
    </section> : null}
    {current ? <article className="share-page" aria-label={t("Shared resource", "分享内容")}>
      <header><p className="fine">{current.preview.kind === "project" ? "Project" : "Team"} · {t("Shared snapshot", "分享快照")}</p>
        <h1 className="account-title">{current.item.subject || current.preview.source.title}</h1>
        <p>{t("From", "来自")} <code>{current.item.sender_account_id}</code> · {t("Expires", "到期")} {current.item.expires_at}</p>
        <button className="btn btn-ghost" type="button" disabled={read.isFetching} onClick={() => void read.refetch()}>{t("Refresh share", "刷新分享")}</button></header>
      <div className="sharing-body">{current.item.body}</div>
      <ShareLink key={id} url={current.item.share_url} />
      <section className="card share-files" aria-labelledby="share-files-title">
        <h2 id="share-files-title">{t("Snapshot files", "快照文件")} · {current.preview.files.length}</h2>
        <p className="fine">{current.preview.source.title} · {t("Source revision", "来源版本")} <code>{current.preview.source.revision}</code></p>
        {current.preview.files.length ? <label>{t("Choose a file", "选择文件")}
          <select value={current.preview.file?.path ?? ""} onChange={(event) => { setPath(event.target.value); setDownload("idle"); }}>
            {current.preview.files.map((file) => <option key={file.path} value={file.path}>{file.path} · {file.size} B</option>)}
          </select></label> : <p>{t("This snapshot has no files.", "此快照没有文件。")}</p>}
        {current.preview.file ? <>
          <h3>{current.preview.file.path}</h3>
          {current.preview.file.state === "text"
            ? <pre className="share-file-text" tabIndex={0} aria-label={t("File contents", "文件内容")}>{current.preview.file.text}</pre>
            : <p>{current.preview.file.state === "too_large"
              ? t("This file exceeds the 64 KiB text preview limit. Download the package to inspect the complete file.", "此文件超过 64 KiB 文本预览上限，请下载资源包查看完整文件。")
              : t("This is a binary file. It is not executed or embedded in this page.", "这是二进制文件，不会在此页面执行或嵌入。")}</p>}
          <p className="fine">SHA-256 <code>{current.preview.files.find((file) => file.path === current.preview.file?.path)?.sha256}</code></p>
        </> : null}
        <button className="btn btn-ghost" type="button" disabled={download === "busy"} onClick={() => {
          setDownload("busy");
          void downloadSharePackage(current.item).then(() => setDownload("done"), () => { setDownload("failed"); void read.refetch(); });
        }}>{t("Download full package", "下载完整资源包")}</button>
        {download === "done" ? <p role="status">{t("Download started. Nothing has been installed or imported.", "已开始下载，没有安装或导入任何内容。")}</p> : null}
        {download === "failed" ? <p role="alert">{t("Download failed. Check access and retry.", "下载失败，请检查权限后重试。")}</p> : null}
      </section>
      {current.preview.dependencies.length ? <details className="card"><summary>{t("Declared dependencies", "声明的依赖")} · {current.preview.dependencies.length}</summary>
        <ul>{current.preview.dependencies.map((dependency) => <li key={dependency.ref}><code>{dependency.ref}</code>{dependency.version ? ` · ${dependency.version}` : ""}</li>)}</ul>
        <p className="fine">{t("Your OC checks actual availability before import.", "导入前会由自己的 OC 检查实际可用性。")}</p></details> : null}
      <section className="card share-targets" aria-labelledby="share-import-title">
        <h2 id="share-import-title">{t("Import into my OC", "导入我的 OC")}</h2>
        <p>{t("Choose where to preview this share. Nothing is imported until you confirm inside that OC.",
          "选择在哪个 OC 中预览这份分享。只有在该 OC 内确认后才会导入。")}</p>
        {home.instances.length ? <ul>{home.instances.map((instance) => {
          const href = shareImportAppHref(instance.cockpit_path, id, instance.id);
          return <li key={instance.id}><strong>{instance.name}</strong> <small>{instance.id}</small>
            {instance.status === "ready" ? <div className="sharing-actions">
              {href ? <a className="btn btn-primary" href={href}>{t("Preview in OC app", "在 OC 客户端预览")}</a> : null}
              {href && /^https?:\/\//.test(instance.cockpit_path)
                ? <a className="btn btn-ghost" href={`/api/home/cockpits/${encodeURIComponent(instance.id)}/open?${new URLSearchParams({ share_id: id })}`}>
                  {t("Preview in this OC's browser", "在此 OC 的浏览器预览")}</a>
                : <p>{t("No browser address is registered for this OC. Use the app on its computer.", "此 OC 未登记浏览器接入地址，请在对应电脑上使用客户端。")}</p>}
            </div> : <p>{t("This OC is not ready yet. Finish setup from your account first.", "此 OC 尚未就绪，请先到账户页完成接入。")}</p>}
            {instance.placement === "local" ? <p className="fine">{t("Open this link on the computer where this OC is installed.", "请在安装此 OC 的电脑上打开客户端链接。")}</p> : null}
          </li>;
        })}</ul> : <p>{t("You can read this share without an OC. Install and claim one before importing.", "没有 OC 也能查看分享；导入前请先安装并认领自己的 OC。")} <a href="/#downloads">{t("Get OC", "获取 OC")}</a></p>}
        <p className="fine">{t("The app never switches connections or grants access just because a link was opened. Your OC verifies its own account and permissions.",
          "打开链接不会自动切换客户端连接或授予权限，目标 OC 会独立校验自己的账号和权限。")}</p>
      </section>
    </article> : null}
  </Page>;
}

function ShareSession({ id }: { readonly id: string }) {
  const { t, language } = useT();
  const session = useQuery(homeQueries.current());
  useEffect(() => { document.title = `${t("Shared resource", "分享内容")} · ContextOctopus`; }, [t, language]);
  useEffect(() => {
    if (session.data?.kind === "ready") rememberSession();
    else if (session.data?.kind === "anonymous") forgetSession();
  }, [session.data?.kind]);
  if (session.isPending) return <Page><p role="status">{t("Checking your account…", "正在检查账号…")}</p></Page>;
  if (session.isError) return <Page><p role="alert">{t("Your account could not be loaded.", "账号读取失败。")}</p>
    <button className="btn btn-primary" type="button" onClick={() => void session.refetch()}>{t("Try again", "重试")}</button></Page>;
  if (session.data.kind === "anonymous") return <SignIn sharing claiming={false} connecting={false}
    loginAvailable={session.data.loginUrl !== null} signInReachable={session.data.signInReachable} />;
  return <SharedResource key={`${session.data.home.account.id}:${id}`} id={id} home={session.data.home} />;
}

export function ShareApplication() {
  const { t } = useT();
  const match = window.location.pathname.match(/^\/share\/([^/]+)\/?$/);
  if (!match || !validShareId(match[1])) return <Page><h1>{t("Invalid share link", "分享链接无效")}</h1></Page>;
  return <ShareSession id={match[1]} />;
}
