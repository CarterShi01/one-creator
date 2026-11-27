import { useEffect, useState } from "react";
import { getPlatformBridge } from "@/platform/runtime";

export function ShareLinkControl({ id, url }: { readonly id: string; readonly url: string | undefined }) {
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => { setCopy("idle"); }, [url]);
  if (!url) return <p>此中心版本尚未提供官网分享链接。</p>;
  let valid = false;
  try {
    const parsed = new URL(url);
    valid = !parsed.username && !parsed.password && !parsed.search && !parsed.hash
      && parsed.pathname === `/share/${id}` && (parsed.protocol === "https:"
        || parsed.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(parsed.hostname));
  } catch { valid = false; }
  if (!valid) return <p role="alert">官方分享链接不符合预期，请重新读取并检查分享中心配置。</p>;
  return <section aria-label="官方分享链接">
    <label>官方分享链接<input readOnly value={url} onFocus={(event) => event.currentTarget.select()} /></label>
    <button type="button" onClick={() => {
      setCopy("idle");
      void getPlatformBridge().copyText(url).then(() => setCopy("copied"), () => setCopy("failed"));
    }}>复制分享链接</button>
    <p>只有发件人和指定收件账号登录后可看；转发链接不会扩大权限。草稿未发送时没有官方链接。</p>
    {copy === "copied" ? <p role="status">分享链接已复制，可以粘贴给好友。</p> : null}
    {copy === "failed" ? <p role="alert">复制失败，请选中上方链接手动复制。</p> : null}
  </section>;
}
