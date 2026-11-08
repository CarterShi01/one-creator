import { useEffect, useId, useRef, useState } from "react";
import { HANDBOOK_PATH, PRODUCT_SITE_PATH } from "./product-entry";
import "./account-menu.css";

/** Official-site account menu (simplified from the workspace chrome menu). */
export function AccountMenu({
  email,
  onLogout,
  displayName,
}: {
  readonly email: string;
  readonly onLogout: () => void;
  readonly displayName?: string;
}) {
  const label = displayName?.trim() || email.trim() || "Account";
  const initial = label.trim().slice(0, 1).toUpperCase() || "A";
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const popoverId = useId();
  useEffect(() => {
    if (!open) return;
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
  }, [open]);
  return <div ref={root} className="oc-account-menu" data-open={open || undefined} data-placement="below">
    <button className="oc-account-menu__trigger" type="button" aria-label={`${email || label} account menu`} aria-expanded={open} aria-controls={popoverId} onClick={() => setOpen((value) => !value)}>
      <b aria-hidden="true">{initial}</b>
      <span><strong>{label}</strong><small>Account</small></span>
      <i aria-hidden="true">⌄</i>
    </button>
    {open ? <div className="oc-account-menu__popover" id={popoverId}>
      <header><span>Signed in as</span><strong>{email || label}</strong></header>
      <a href={PRODUCT_SITE_PATH}>Product site</a>
      <a href={HANDBOOK_PATH}>Help &amp; docs</a>
      <button type="button" onClick={onLogout}>Sign out</button>
    </div> : null}
  </div>;
}
