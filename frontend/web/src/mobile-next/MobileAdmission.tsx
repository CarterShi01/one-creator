import { useEffect, useMemo } from "react";
import { admissionApi } from "@/query";
import { BrandMark } from "@/ui/primitives/BrandMark";

export function MobileAdmission() {
  const entry = useMemo(() => {
    const url = new URL(window.location.href), error = url.searchParams.get("auth_error");
    url.searchParams.delete("auth_error");
    return { error, href: `${url.pathname}${url.search}` };
  }, []);
  useEffect(() => { if (!entry.error) admissionApi.signIn(entry.href); }, [entry]);
  return <main className="oc-mobile-next__state"><BrandMark /><h1>登录 OC</h1>
    <p role={entry.error ? "alert" : "status"}>{entry.error === "cancelled" ? "你已取消登录，内容没有改变。"
      : entry.error === "identity_not_linked" ? "这个邮箱尚未获准访问此 OC，请联系管理员。"
        : entry.error ? "登录没有完成，请重新尝试。" : "正在前往安全登录页…"}</p>
    <a className="oc-mobile-next__primary" href={admissionApi.loginUrl(entry.href)}>继续登录</a>
  </main>;
}
