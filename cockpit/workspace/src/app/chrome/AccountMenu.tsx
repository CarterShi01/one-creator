import { useEffect, useId, useRef, useState } from "react";
import "./account-menu.css";

export function AccountMenu({
  email,
  managementHref,
  onManage,
  managementLabel,
  productSiteHref,
  handbookHref = "/handbook/",
  onLogout,
  placement = "below",
  displayName,
}: {
  readonly email: string;
  readonly managementHref?: string;
  /** Native hosts open Account management through the platform bridge instead of a link. */
  readonly onManage?: () => void;
  readonly managementLabel?: string;
  /** Official product site; hidden when this OC server announces none. */
  readonly productSiteHref?: string | null;
  readonly handbookHref?: string;
  readonly onLogout: () => void;
  readonly placement?: "below" | "above";
  readonly displayName?: string;
}) {
  const label = displayName?.trim() || email.trim() || "Account";
  const initial = label.trim().slice(0, 1).toUpperCase() || "A";
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const popoverId = useId();
  useEffect(() => {
    if (!open) return;
    if (placement === "above") root.current?.querySelector<HTMLElement>(".oc-account-menu__popover a")?.focus();
    const dismiss = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        root.current?.querySelector<HTMLButtonElement>(".oc-account-menu__trigger")?.focus();
      }
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", close);
    };
  }, [open, placement]);
  return <div ref={root} className="oc-account-menu" data-open={open || undefined} data-placement={placement}>
    <button className="oc-account-menu__trigger" type="button" aria-label={`${email || label} account menu`} aria-expanded={open} aria-controls={popoverId} onClick={() => setOpen((value) => !value)}>
      <b aria-hidden="true">{initial}</b>
      <span><strong>{label}</strong><small>Account</small></span>
      <i aria-hidden="true">⌄</i>
    </button>
    {open ? <div className="oc-account-menu__popover" id={popoverId}>
      <header><span>Signed in as</span><strong>{email || label}</strong></header>
      {onManage && managementLabel ? <button type="button" onClick={() => { setOpen(false); onManage(); }}>{managementLabel}</button>
        : managementHref && managementLabel ? <a href={managementHref}>{managementLabel}</a> : null}
      {productSiteHref ? <a href={productSiteHref}>Product site</a> : null}
      <a href={handbookHref}>Help &amp; docs</a>
      <button type="button" onClick={onLogout}>Sign out</button>
    </div> : null}
  </div>;
}
