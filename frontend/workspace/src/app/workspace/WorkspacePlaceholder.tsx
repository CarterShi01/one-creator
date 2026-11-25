import { useEffect, useState } from "react";
import { BrandMark } from "@/ui/primitives";

/** After this long without an answer, the placeholder says what it is waiting for. */
const SLOW_MS = 3_000;

/**
 * The window's frame while the server confirms who is signed in, before any
 * cached content exists. It has the shape of the real shell (sidebar, header,
 * page) but no navigation, names or data: nothing private shows before the
 * session is verified, and nothing in it can be clicked.
 */
export function WorkspaceShellPlaceholder() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, []);
  return <main className="oc-shell-placeholder" data-shell-placeholder aria-busy="true">
    <p className="oc-visually-hidden" role="status">正在恢复工作面，验证服务端会话后继续。</p>
    <div className="oc-shell-placeholder__sidebar" aria-hidden="true">
      <span className="oc-shell-placeholder__brand"><BrandMark /></span>
      <span className="oc-shell-placeholder__nav">{Array.from({ length: 6 }, (_, index) => <i key={index} />)}</span>
    </div>
    <div className="oc-shell-placeholder__work">
      <div className="oc-shell-placeholder__header" aria-hidden="true"><i /><i /></div>
      <div className="oc-shell-placeholder__canvas">
        <div aria-hidden="true" className="oc-shell-placeholder__page"><i data-shape="title" /><i /><i data-short /><i data-shape="block" /><i /><i data-short /></div>
        {slow ? <p className="oc-shell-placeholder__note">正在核对账号，服务端回应较慢时需要多等几秒。</p> : null}
      </div>
    </div>
  </main>;
}
