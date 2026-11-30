import { useEffect, useState } from "react";
import { getPlatformBridge } from "@/platform/runtime";

export function ShareLinkControl({ id, url }: { readonly id: string; readonly url: string | undefined }) {
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => { setCopy("idle"); }, [url]);
  if (!url) return <p>这份分享暂时没有可复制的链接。</p>;
  let valid = false;
  try {
    const parsed = new URL(url);
    valid = !parsed.username && !parsed.password && !parsed.search && !parsed.hash
      && parsed.pathname === `/share/${id}` && (parsed.protocol === "https:"
        || parsed.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(parsed.hostname));
  } catch { valid = false; }
  if (!valid) return <p role="alert">分享链接看起来不对，为安全起见没有显示。请重新读取；仍然如此请检查分享服务的设置。</p>;
  return <section aria-label="分享链接">
    <label>分享链接<input readOnly value={url} onFocus={(event) => event.currentTarget.select()} /></label>
    <button type="button" onClick={() => {
      setCopy("idle");
      void getPlatformBridge().copyText(url).then(() => setCopy("copied"), () => setCopy("failed"));
    }}>复制分享链接</button>
    <p>只有你和指定的收件人登录后能打开；链接被转发给别人也打不开。</p>
    {copy === "copied" ? <p role="status">分享链接已复制，可以粘贴给好友。</p> : null}
    {copy === "failed" ? <p role="alert">复制失败，请选中上方链接手动复制。</p> : null}
  </section>;
}
