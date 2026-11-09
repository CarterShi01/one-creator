import { useEffect, useId, useRef, useState } from "react";
import { useT } from "./i18n";

/** Who is signed in, with the way out. */
export function AccountMenu({ email, displayName, onLogout }: {
  readonly email: string;
  readonly displayName: string;
  readonly onLogout: () => void;
}) {
  const { t } = useT();
  const label = displayName.trim() || email.trim();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const popoverId = useId();
  useEffect(() => {
    if (!open) return;
    const dismiss = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const close = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  return <div ref={root} className="account-menu">
    <button ref={trigger} className="account-menu-trigger" type="button" aria-label={t("Account menu", "账户菜单")}
      aria-expanded={open} aria-controls={popoverId} onClick={() => setOpen((value) => !value)}>
      <span aria-hidden="true">{(label || "?").slice(0, 1).toUpperCase()}</span>
    </button>
    {open ? <div className="account-menu-popover" id={popoverId}>
      <p><small>{t("Signed in as", "当前登录")}</small><strong>{email || label}</strong></p>
      <a href="/handbook/">{t("Help", "帮助")}</a>
      <a href="/privacy.html">{t("Privacy", "隐私")}</a>
      <button type="button" onClick={onLogout}>{t("Sign out", "退出登录")}</button>
    </div> : null}
  </div>;
}
