import { useState } from "react";
import { useT } from "./i18n";

export function ShareLink({ url }: { readonly url: string | undefined }) {
  const { t } = useT();
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  if (!url) return <p className="fine">{t("This center version does not provide share links yet.", "此中心版本尚未提供分享链接。")}</p>;
  return <section className="share-link" aria-label={t("Official share link", "官方分享链接")}>
    <label>{t("Official share link", "官方分享链接")}
      <input readOnly value={url} onFocus={(event) => event.currentTarget.select()} /></label>
    <div className="sharing-actions">
      <button className="btn btn-ghost" type="button" onClick={() => {
        setCopy("idle");
        if (!navigator.clipboard) { setCopy("failed"); return; }
        void navigator.clipboard.writeText(url).then(() => setCopy("copied"), () => setCopy("failed"));
      }}>{t("Copy share link", "复制分享链接")}</button>
      <a className="btn btn-ghost" href={url}>{t("Open share page", "打开分享页")}</a>
    </div>
    <p className="fine">{t("Only the sender and named recipients can view it after signing in. Forwarding this link does not add recipients.",
      "只有发件人和指定收件账号登录后可看；转发链接不会增加收件人。")}</p>
    {copy === "copied" ? <p role="status">{t("Share link copied.", "分享链接已复制。")}</p> : null}
    {copy === "failed" ? <p role="alert">{t("Clipboard unavailable. Select the link above and copy it manually.", "剪贴板不可用，请选中上方链接手动复制。")}</p> : null}
  </section>;
}
