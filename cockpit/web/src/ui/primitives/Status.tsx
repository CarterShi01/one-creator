import type { ReactNode } from "react";

type StatusTone = "neutral" | "success" | "warning" | "critical" | "info";

export function StatusBadge({ children, tone = "neutral" }: { children: ReactNode; tone?: StatusTone }) {
  return <span className={`ui-status ui-status--${tone}`}>{children}</span>;
}

export function StatusDot({ tone = "neutral" }: { tone?: StatusTone }) {
  return <span className={`ui-status-dot ui-status-dot--${tone}`} aria-hidden="true" />;
}
