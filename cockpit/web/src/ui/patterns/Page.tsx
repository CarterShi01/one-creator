import type { ReactNode } from "react";

export function PageScaffold({
  eyebrow,
  title,
  description,
  actions,
  children,
  className,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`ui-page-scaffold ${className ?? ""}`.trim()}>
      <header className="ui-page-header">
        <div className="ui-page-identity">
          {eyebrow ? <span className="ui-page-eyebrow">{eyebrow}</span> : null}
          <h1>{title}</h1>
          {description ? <p>{description}</p> : null}
        </div>
        {actions ? <div className="ui-page-actions">{actions}</div> : null}
      </header>
      <div className="ui-page-body">{children}</div>
    </section>
  );
}

export function PageToolbar({
  leading,
  trailing,
  label = "页面工具栏",
}: {
  leading?: ReactNode;
  trailing?: ReactNode;
  label?: string;
}) {
  return (
    <div className="ui-page-toolbar" role="toolbar" aria-label={label}>
      <div className="ui-page-toolbar-leading">{leading}</div>
      <div className="ui-page-toolbar-trailing">{trailing}</div>
    </div>
  );
}

export function SectionHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="ui-section-header">
      <div>
        {eyebrow ? <span className="ui-section-eyebrow">{eyebrow}</span> : null}
        <h2>{title}</h2>
        {description ? <p>{description}</p> : null}
      </div>
      {actions ? <div className="ui-section-actions">{actions}</div> : null}
    </header>
  );
}

export function SurfaceHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="ui-surface-header">
      <div>
        <h2>{title}</h2>
        {description ? <p>{description}</p> : null}
      </div>
      {actions ? <div className="ui-surface-actions">{actions}</div> : null}
    </header>
  );
}
